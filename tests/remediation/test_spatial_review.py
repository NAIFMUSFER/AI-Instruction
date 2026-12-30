"""New design checks must never be inferred from user/project identifiers."""
from copy import deepcopy
import json
from pathlib import Path
import sys
from types import SimpleNamespace
import unittest

sys.path[:0] = [str(Path(__file__).resolve().parents[2]), str(Path(__file__).resolve().parent)]
import acs_design_library as library
import acs_design_rules as rules
import acs_designer_workspace as designer
import acs_openai_design as design
import acs_plan_review as plan_review
import acs_programs as programs
import acs_self_heal as heal
import acs_spatial_review as spatial
import acs_workspace_service as service
from acs_plan_review import PlanWorkspace
from acs_plan_semantic_locks import build_lock_manifest
from test_layout_repair import draft
from test_spatial_intent import door, plan, room


def pair():
    return plan(room("dining", 0, 0, id="table"), room("majlis", 3, 0, id="guests"))


def furnished():
    model = draft()
    model.update(levels=[dict(template="ground", index=0)], site=dict(w=25, d=25))
    return model


def warehouse():
    b = furnished()
    b.update(floor_height=3.2, wall_h=3, meta=dict(type="warehouse"))
    b["levels"][0]["height"] = 3.2
    r = b["floors"]["ground"]["rooms"][0]
    r.update(role="storage", objects=[], lanes=[
        dict(kind="pedestrian", id="walk", x=.2, z=1.2, w=3.6, d=1.5, dir="x"),
        dict(kind="forklift", id="lift", x=.1, z=.2, w=3.8, d=1.4, dir="x")])
    return b


class SpatialReview(unittest.TestCase):
    brief = "باب بين المقلط والمجلس"

    def test_independent_uses_preserved_and_small_components_are_scoped(self):
        for b in ("استراحة عائلية بها ملعب صغير متعدد الاستخدامات ومستودع لأدوات الحديقة",
                  "استراحة مع ملعب رياضي متعدد الاستعمالات ومخزن مواد غذائية ملاصق للمطبخ والحجر المحلي"):
            self.assertEqual(rules._building(b), ("istiraha", True))
            self.assertTrue(programs.read_type(b)["confident"])
        self.assertEqual(rules.kind_of("مبنى متعدد الاستخدامات"), "mixed_use")
        self.assertEqual(rules.kind_of("مستودع لوجستي مع رفوف بالتات"), "warehouse")
        self.assertEqual(rules.kind_of("استراحة ومجلس", chosen="villa"), "villa")
        self.assertEqual(rules.kind_of("محل بيع ملابس"), "retail")

    def test_provider_receives_guidance_and_the_entire_description(self):
        body = design.request(self.brief)["input"]
        self.assertEqual(body.count(self.brief), 1)
        self.assertIn("غرفة الطعام والمجلس", body)
        self.assertNotIn("Spatial checks", rules.text("مستودع بمساحة واسعة"))

    def test_catalogue_never_adds_a_room_or_optional_dimensions_to_another_type(self):
        parts = [dict(role="kitchen", clear_m=[4, 5]), dict(role="dining", clear_m=[6, 5])]
        def matched(brief, **kwargs):
            return library.matched_parts(None, dict(brief=brief, **kwargs), catalog=parts)
        self.assertEqual(matched("استراحة، مطبخ 4×5"), parts[:1])
        self.assertFalse(matched("استراحة، مطبخ وغرفة طعام"))
        self.assertFalse(matched("استراحة، مطبخ 4×6"))
        self.assertFalse(matched("استراحة، مطبخ 4×5", source_id="x"))

    def test_a_missing_relation_is_asked_once_and_corrected_only_when_it_was_read_right(self):
        b = pair()
        b.update(site=dict(w=15, d=15), floor_height=3.2, wall_h=3, wall_t=.2, meta=dict(type="istiraha"))
        b["levels"][0].update(index=0, height=3.2)
        for r in b["floors"]["g"]["rooms"]:
            r["name"] = r["role"]
            r["rect"][0] += 2
            r["rect"][1] += 3
        for new in (False, True):
            ws = PlanWorkspace(service.existing_geometry_verifier)
            m = spatial.start(b, self.brief) if new else b
            rev = ws.propose(m, brief=self.brief, requirements=[], expected_head=None, note="test")
            report = ws.review(rev.id)
            found = [i for i in report["issues"] if i["code"] == "SPATIAL_RELATION"]
            self.assertEqual(len(found), int(new))
            relation = lambda judgement=None: [i for i in service.correctable(rev, report, judgement) if i["code"] == "SPATIAL_RELATION"]
            self.assertEqual(relation(), [])                 # nobody pays for a sentence that may be misread
            if new:
                [issue] = found
                self.assertIn(issue["room_ref"][1], ("guests", "table"))
                self.assertEqual(plan_review.holding(found), [])
                self.assertEqual(issue["ask"]["understood"], "باب مباشر بين غرفة الطعام والمجلس")
                self.assertIn(issue["ask"]["said"], self.brief)
                self.assertTrue(issue["ask"]["key"])
                [asked] = [f for f in service.word_findings(rev, report["issues"]) if f["said"] == issue["message"]]
                self.assertEqual(len(relation(dict(demands=[], right=[dict(key=asked["key"], said=asked["said"])]))), 1)
            else:                                            # an older design is told, and asked nothing
                self.assertFalse([n for n in report["advisories"] if n["code"] == "SPATIAL_RELATION" and n.get("ask")])

    def test_no_false_success_on_missing_structure(self):
        b = pair()
        b["floors"]["g"]["rooms"][0]["rect"] = []
        errors, notes = spatial.findings(b, self.brief)
        self.assertFalse(errors)
        self.assertEqual([n["code"] for n in notes], ["SPATIAL_RELATION"])

    def test_correction_cannot_sacrifice_a_measured_connection(self):
        b = pair()
        b["floors"]["g"]["rooms"][0]["doors"].append(door("E"))
        m = spatial.start(b, self.brief)
        missing = deepcopy(m)
        missing["floors"]["g"]["rooms"][0]["doors"] = []
        self.assertFalse(spatial.preserved(m, missing, self.brief))
        self.assertTrue(spatial.preserved(missing, m, self.brief))
        self.assertFalse(spatial.preserved(m, b, self.brief))

    def test_removed_on_import_and_skipped_for_existing_sources(self):
        b = furnished()
        b["meta"][spatial.VERSION_KEY] = spatial.VERSION
        self.assertFalse(spatial.enabled(designer.parsed_building(json.dumps(b).encode())))
        b["meta"] = dict(acs_plan_source=dict(file="test"))
        self.assertIs(spatial.start(b, self.brief), b)

    def test_scanned_repaired_disclosed_and_idempotent(self):
        b = furnished()
        first = deepcopy(b)
        m = spatial.start(b, "")
        self.assertEqual(b, first)
        self.assertTrue(spatial.enabled(m))
        self.assertEqual([row["status"] for row in heal.view_rows(m)], ["applied"])
        self.assertEqual(spatial.findings(m, ""), ([], []))
        self.assertEqual(spatial.start(m, ""), m)

    def test_what_was_moved_is_said_once_with_its_place_and_its_name(self):
        b = furnished()
        r = b["floors"]["ground"]["rooms"][0]
        chair = dict(kind="chair", z=.65, w=.4, d=.4, h=.9)
        r.update(name="", objects=[dict(chair, id="a", x=.8), dict(chair, id="b", x=1.3)])
        said = [row["text"] for row in heal.view_rows(spatial.start(b, ""))]
        self.assertEqual(said, ["في الدور الأرضي، «غرفة نوم»: نُقل «كرسي» (عدد 2) ليخلو مسار فتح الباب، والمقاس والاتجاه كما هما."])

    def test_a_repair_never_touches_a_room_the_owner_locked(self):
        b = furnished()
        for locks, moved in (((), True), ((("ground", "suite"),), False)):
            head = SimpleNamespace(locked_rooms=locks)
            m = service._spatially_reviewed(b, "", head, repair=True)
            self.assertEqual((m["floors"] != b["floors"], spatial.enabled(m)), (moved, True))
        chair = [dict(kind="element", template="ground", room_id="suite", collection="objects",
                      element_id=b["floors"]["ground"]["rooms"][0]["objects"][0]["id"], properties=["x", "z"])]
        head = SimpleNamespace(locked_rooms=(), model=b, semantic_lock_manifest=build_lock_manifest(b, chair))
        m = service._spatially_reviewed(b, "", head, repair=True)          # one piece locked where it stands
        self.assertEqual((m["floors"], spatial.enabled(m)), (b["floors"], True))
        kept = service._spatially_reviewed(b, "", None, repair=False)      # drawn from an earlier version
        self.assertEqual((kept["floors"], spatial.enabled(kept)), (b["floors"], True))
        for command, how in (({}, "repair"), (dict(expected_head="x"), "repair"), (dict(reference_revision_id="x"), "mark"),
                             (dict(resume_job_id="x"), "mark"), (dict(source_id="x"), None)):
            self.assertEqual(service.spatial_admission(command), how, command)

    def test_protected_item_stays_put_and_the_clash_is_reported(self):
        b = furnished()
        b["floors"]["ground"]["rooms"][0]["objects"][0]["locked"] = True
        m = spatial.start(b, "")
        self.assertEqual(b["floors"], m["floors"])
        self.assertEqual(spatial.findings(m, "")[0][0]["code"], spatial.SWING)

    def swing_of(self, *items, brief="", **door):
        """The door findings of a 4 x 4 m bedroom with a 1 m door on its north wall."""
        b = furnished()
        r = b["floors"]["ground"]["rooms"][0]
        r.update(name="غرفة النوم", objects=[dict(id=str(i), **item) for i, item in enumerate(items)])
        r["doors"][0].update(door)
        b["meta"][spatial.VERSION_KEY] = spatial.VERSION
        return [[f for f in rows if f["code"] == spatial.SWING] for rows in spatial.findings(b, brief)]

    def test_what_lies_flat_or_hangs_above_the_door_does_not_stop_it(self):
        at = dict(x=1.1, z=.8, w=1.2, d=.9)
        for item in (dict(at, kind="rug", h=.02), dict(at, kind="rug"), dict(at, kind="prayer_rows", h=.02),
                     dict(at, kind="mat", name="سجادة مدخل"), dict(at, kind="parking"),
                     dict(at, kind="سترة هواء", h=.3, y=2.2), dict(at, kind="stairs", h=3.2), dict(at, kind="stair", h=3.2)):
            self.assertEqual(self.swing_of(item), [[], []], item)
        for item in (dict(at, kind="shower"), dict(at, kind="shelf", h=.4, y=1.2), dict(at, kind="رخام", h=.06)):
            self.assertEqual(len(self.swing_of(item)[0]), 1, item)      # a tray, a shelf at head height, a step

    def test_a_stair_under_any_of_its_names_does_not_stop_its_own_door(self):
        at = dict(x=1.1, z=.8, w=1.2, d=.9, h=3.2)
        for kind in ("staircase", "stair_flight", "spiral_stair", "stair_landing", "stair_railing", "handrail", "main_staircase", "stairs_2",
                     "درج حلزوني", "سلالم", "بسطة الدرج", "درابزين الدرج"):
            self.assertEqual(self.swing_of(dict(at, kind=kind)), [[], []], kind)
        for kind in ("under_stair_cabinet", "stair_storage", "step_stool", "خزانة تحت الدرج", "وحدة أدراج"):
            self.assertEqual(len(self.swing_of(dict(at, kind=kind))[0]), 1, kind)

    def test_a_loose_piece_blocks_only_a_door_no_person_can_pass(self):
        # The 1 m leaf stops at the seat's far near-corner, 0.75 m deep and 0.575 m across, so it leaves
        # 0.75 / hypot(0.75, 0.575) = 0.79 m; then 0.35 m deep and 0.825 m across, 0.39 m.
        seat = dict(kind="chair", name="كرسي زائر", w=.45, d=.5, h=.9)
        issues, notes = self.swing_of(dict(seat, x=.85, z=1.1))
        self.assertEqual((issues, len(notes)), ([], 1))
        self.assertIn("«كرسي زائر»", notes[0]["message"])
        self.assertIn("(0.79 م)", notes[0]["message"])
        self.assertEqual((notes[0]["severity"], notes[0]["room_ref"]), ("advisory", ["ground", "suite"]))
        issues, notes = self.swing_of(dict(seat, x=1.1, z=.7))
        self.assertEqual((len(issues), notes), (1, []))
        for words in ("«غرفة النوم»", "بابها إلى الخارج", "«كرسي زائر»", "0.39 م فقط"):
            self.assertIn(words, issues[0]["message"])

    def test_a_piece_that_stays_blocks_unless_the_other_jamb_clears_it(self):
        # A basin at the far edge of the leaf's way: a chair there would be a note.
        basin = dict(w=.45, d=.5, h=.9, z=1.1)
        for x, kind, blocked in ((1., "sink", 1), (1., "chair", 0), (.4, "sink", 0)):
            issues, notes = self.swing_of(dict(basin, kind=kind, x=x))
            self.assertEqual((len(issues), len(notes)), (blocked, 1 - blocked), (kind, x))
        self.assertIn("«مغسلة»", notes[0]["message"])
        self.assertIn("تعليق الباب على الجهة الأخرى", notes[0]["message"])
        issues, _ = self.swing_of(dict(basin, kind="chair", x=1., locked=True))
        self.assertIn("بقطعة ثابتة في مكانها: «كرسي»", issues[0]["message"])
        issues, _ = self.swing_of(dict(basin, kind="sink", x=1.), dict(basin, kind="chair", x=1.2))
        self.assertIn("بقطعة ثابتة في مكانها: «مغسلة»، ومعها «كرسي».", issues[0]["message"])

    def test_limits_prevent_large_swing_expansion(self):
        b = furnished()
        b["levels"] *= 80
        m = spatial.start(b, "")
        self.assertEqual(spatial.findings(m, "")[1][0]["code"], "SWING_NOT_VERIFIED")

    def test_limits_count_every_drawn_layer_and_repeated_footprint(self):
        for layer in ("racks", "stations"):
            b = furnished()
            r = b["floors"]["ground"]["rooms"][0]
            r[layer] = r.pop("objects")
            m = spatial.start(b, "")
            self.assertTrue(spatial.enabled(m))
            self.assertEqual(spatial.findings(m, "")[0][0]["code"], spatial.SWING)
            r[layer] *= 1501
            self.assertFalse(spatial._bounded(b))
        for layer in ("objects", "stations"):
            b = furnished()
            r = b["floors"]["ground"]["rooms"][0]
            item = r.pop("objects")[0]
            r[layer] = [dict(item, id=str(i), pitch=.01, count=60) for i in range(26)]
            self.assertFalse(spatial._bounded(b))
            self.assertEqual(spatial.findings(b, "")[1][0]["code"], "SWING_NOT_VERIFIED")
        b = furnished()
        b["floors"]["ground"]["rooms"][0]["doors"] *= 513
        self.assertFalse(spatial._bounded(b))

    def test_keep_fixture_count_door_and_locked_position_during_correction(self):
        b = furnished()
        b["meta"][spatial.VERSION_KEY] = spatial.VERSION
        for field in ("objects", "doors"):
            missing = deepcopy(b)
            missing["floors"]["ground"]["rooms"][0][field] = []
            self.assertFalse(spatial.preserved(b, missing, ""))
        for patch in ({"rot": 45}, {"x": 10}, {"w": .05}):
            hidden = deepcopy(b)
            hidden["floors"]["ground"]["rooms"][0]["objects"][0].update(patch)
            self.assertFalse(spatial.preserved(b, hidden, ""))
        for protected in ("unlocked", "item", "room", "parent"):
            old = deepcopy(b)
            room = old["floors"]["ground"]["rooms"][0]
            if protected == "item":
                room["objects"][0]["locked"] = True
            if protected == "room":
                room["locked"] = True
            if protected == "parent":
                old["levels"][0]["locked"] = True
            moved = deepcopy(old)
            moved["floors"]["ground"]["rooms"][0]["objects"][0]["x"] = 3
            self.assertEqual(spatial.preserved(old, moved, ""), protected == "unlocked")

    def test_correction_gate_refuses_deletion_of_a_clashing_locked_item(self):
        b, brief = furnished(), "استراحة، كرسي ثابت"
        b.update(floor_height=3.2, wall_h=3)
        b["levels"][0]["height"] = 3.2
        b["meta"]["type"] = "istiraha"
        b["floors"]["ground"]["rooms"][0]["objects"][0]["locked"] = True
        ws = PlanWorkspace(service.existing_geometry_verifier)
        rev = ws.propose(spatial.start(b, brief), brief=brief, requirements=[], expected_head=None, note="test")
        report = ws.review(rev.id)
        seen = []

        def remove(model, findings):
            seen.extend(f["code"] for f in findings)
            candidate = deepcopy(model)
            candidate["floors"]["ground"]["rooms"][0]["objects"] = []
            return candidate

        kept, _, left = service.correction_gate(ws, rev, report, service.blocking_issues(rev.model, report),
                                                [], brief, "test", remove)
        self.assertIn(spatial.SWING, seen)
        self.assertIn(spatial.SWING, [issue["code"] for issue in left])
        self.assertEqual(kept.id, rev.id)

    def test_lane_overlap_uses_corners_not_furniture_centres_or_floor_names(self):
        model = spatial.start(warehouse(), "مستودع")
        self.assertTrue(spatial.enabled(model))
        lanes = model["floors"]["ground"]["rooms"][0]["lanes"]
        lanes[0].update(z=1.6, d=2.2)
        model["meta"]["acs_item_anchor"] = "centre"
        self.assertEqual(spatial.findings(model, ""), ([], []))  # edge contact only
        lanes[0]["z"] -= .1
        self.assertEqual(spatial.findings(model, "")[0][0]["code"], spatial.LANE_OVERLAP)
        upper = model["floors"]["upper"] = deepcopy(model["floors"]["ground"])
        model["levels"].append(dict(index=1, template="upper"))
        upper["rooms"][0]["lanes"].pop(0)
        lanes[1]["kind"] = "zone"
        self.assertEqual(spatial.findings(model, ""), ([], []))

    def test_a_walkway_across_the_forklifts_way_is_a_note_and_one_along_it_blocks(self):
        model = spatial.start(warehouse(), "مستودع")
        room = model["floors"]["ground"]["rooms"][0]
        room["name"] = "الاستلام"
        walk, lift = room["lanes"]
        lift.update(x=.1, z=.2, w=3.8, d=1.4)
        walk.update(x=1.5, z=.1, w=1., d=3.8)                   # straight across it
        issues, notes = spatial.findings(model, "")
        self.assertEqual((issues, [n["severity"] for n in notes]), ([], ["advisory"]))
        self.assertIn("«الاستلام»: يعبر مسار المشاة مسار الرافعة الشوكية في موضع واحد", notes[0]["message"])
        self.assertEqual(notes[0]["room_ref"], ["ground", "suite"])
        self.assertTrue(spatial.preserved(model, deepcopy(model), ""))     # an edit beside it is not refused for it
        walk.update(x=.1, z=1., w=3.8, d=1.)                    # along it: 60 cm of the forklifts' way
        issues, notes = spatial.findings(model, "")
        self.assertEqual((len(issues), notes), (1, []))
        self.assertIn("في شريط واحد طوله 3.80 م وعرضه 0.60 م", issues[0]["message"])
        walk["z"] = lift["z"] + lift["d"] - .001                # a rounding of the drawing, not a strip
        self.assertEqual(spatial.findings(model, ""), ([], []))

    def test_lane_correction_cannot_drop_relabel_hide_shrink_or_move_a_fixed_path(self):
        for edit in ("delete", "fixed", "kind", "wrong", "width", "outside", "new"):
            with self.subTest(edit=edit):
                m = spatial.start(warehouse(), "")
                lane = m["floors"]["ground"]["rooms"][0]["lanes"][0]
                if edit == "fixed":
                    lane["fixed"] = True
                if edit == "new":
                    lane["z"] = 2
                trial = deepcopy(m)
                routes = trial["floors"]["ground"]["rooms"][0]["lanes"]
                routes[0]["z"] = 2
                if edit == "delete":
                    routes.pop(0)
                elif edit == "kind":
                    routes[0]["kind"] = "zone"
                elif edit in ("new", "wrong"):
                    routes[0]["z"] = .3
                elif edit == "width":
                    routes[0]["d"] = .1
                elif edit == "outside":
                    routes[0]["x"] = 10
                    self.assertEqual(spatial.findings(trial, "")[1][0]["code"], "LANE_OVERLAP_NOT_VERIFIED")
                self.assertFalse(spatial.preserved(m, trial, ""))

    def test_warehouse_overlap_reaches_correction_and_accepts_an_actual_fix(self):
        brief = "مستودع، مسار المشاة منفصل عن مسار الرافعة الشوكية"
        ws = PlanWorkspace(service.existing_geometry_verifier)
        rev = ws.propose(spatial.start(warehouse(), brief), brief=brief, requirements=[], expected_head=None, note="test")
        report = ws.review(rev.id)
        self.assertFalse(report["can_approve"])
        seen = []

        def separate(model, findings):
            seen.extend(f["room_ref"] for f in findings if f["code"] == spatial.LANE_OVERLAP)
            trial = deepcopy(model)
            trial["floors"]["ground"]["rooms"][0]["lanes"][0]["z"] = 2
            return trial

        fixed, _, left = service.correction_gate(ws, rev, report, service.blocking_issues(rev.model, report),
                                                [], brief, "test", separate)
        self.assertEqual(seen, [["ground", "suite"]])
        self.assertNotIn(spatial.LANE_OVERLAP, [issue["code"] for issue in left])
        self.assertEqual(fixed.model["floors"]["ground"]["rooms"][0]["lanes"][0]["z"], 2)


if __name__ == "__main__":
    unittest.main()
