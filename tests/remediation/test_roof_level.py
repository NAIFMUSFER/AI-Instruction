# -*- coding: utf-8 -*-
"""Canonical roof level: model data, measured separately, approved and compiled.

Synthetic models only. No provider call. Not a structural or code check.
"""
import copy
import json
import os
import sys
import tempfile
import unittest

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), '..', '..'))
sys.path.insert(0, ROOT)
sys.path.insert(0, os.path.join(ROOT, 'tests', 'remediation'))

import acs_arch                                                    # noqa: E402
import acs_roof                                                    # noqa: E402
from acs_plan_bridge import existing_geometry_verifier              # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace                 # noqa: E402
from acs_plan_scorecard import measure_plan                         # noqa: E402
from tools.acs_plan_handoff import compile_approved_baseline, verify_compiled_artifact  # noqa: E402
from tools.generate_delivery_fixtures import fixtures               # noqa: E402


def room(rid, rect):
    return {"id": rid, "name": rid, "role": "living", "rect": rect,
            "walls": ["N", "S", "W", "E"], "doors": [], "windows": [], "points": []}


def model(rooms, **extra):
    m = {"meta": {"type": "residential"}, "site": {"w": 40, "d": 40}, "wall_h": 3,
         "wall_t": 0.2, "floor_height": 3.2,
         "levels": [{"index": 0, "template": "g"}], "floors": {"g": {"rooms": rooms}}}
    m.update(extra)
    return m


class RoofLevel(unittest.TestCase):
    def test_single_room_gets_a_full_parapet_and_the_input_is_untouched(self):
        src = model([room("a", [2, 2, 10, 6])])
        before = copy.deepcopy(src)
        out, report = acs_roof.add_flat_roof_level(src)
        self.assertEqual(src, before)
        level = out["levels"][-1]
        self.assertEqual((level["kind"], level["auto"], level["index"]), ("roof", True, 1))
        self.assertAlmostEqual(level["elevation"], 3.2)
        deck = out["floors"][level["template"]]["rooms"][0]
        self.assertEqual(deck["id"], "roof_a")
        self.assertEqual(sorted(deck["walls"]), ["E", "N", "S", "W"])
        self.assertEqual(deck["wall_h"], 0.9)
        self.assertEqual((deck["doors"], deck["windows"]), ([], []))
        self.assertAlmostEqual(report["parapet_length_m"], 32.0)
        self.assertAlmostEqual(report["deck_area_m2"], 60.0)
        self.assertEqual(report["parapet_gaps"], [])
        self.assertFalse(report["occupied_floor"])

    def test_shared_edges_carry_no_parapet(self):
        out, report = acs_roof.add_flat_roof_level(
            model([room("a", [0, 0, 6, 5]), room("b", [6, 0, 4, 5])]))
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertNotIn("E", decks["roof_a"]["walls"])
        self.assertNotIn("W", decks["roof_b"]["walls"])
        self.assertAlmostEqual(report["parapet_length_m"], 2 * (10 + 5))

    def test_l_shape_guards_the_open_stretch_of_a_partly_shared_edge(self):
        # 12 m² L: a 4x2 bar with a 2x2 leg under its west half. The bar's south
        # edge drops off the roof over its east half. That stretch was only
        # disclosed as a gap; it now carries the facade parapet as a span, without
        # a stub across the leg's deck and without cutting the bar's deck.
        out, report = acs_roof.add_flat_roof_level(
            model([room("bar", [0, 0, 4, 2]), room("leg", [0, 2, 2, 2])]))
        self.assertAlmostEqual(report["deck_area_m2"], 12.0)
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertEqual(sorted(decks), ["roof_bar", "roof_leg"])
        self.assertEqual(decks["roof_bar"]["rect"], [0, 0, 4, 2])
        self.assertNotIn("S", decks["roof_bar"]["walls"])   # half shared: no whole-edge wall
        self.assertEqual(decks["roof_bar"]["parapet_spans"], [{"edge": "S", "start_m": 2.0, "end_m": 4.0}])
        self.assertNotIn("N", decks["roof_leg"]["walls"])   # fully shared
        self.assertNotIn("parapet_spans", decks["roof_leg"])
        self.assertEqual(report["parapet_gaps"], [])
        self.assertAlmostEqual(report["parapet_length_m"], 4 + 2 + 2 + 2 + 2 + 4)
        # An open deck (no parapet) still discloses the same stretch as a gap.
        _, open_deck = acs_roof.add_flat_roof_level(
            model([room("bar", [0, 0, 4, 2]), room("leg", [0, 2, 2, 2])]), parapet_h=0)
        self.assertEqual(open_deck["parapet_gaps"], [{"room_id": "bar", "edge": "S", "open_length_m": 2.0}])

    def test_every_courtyard_edge_of_the_roof_carries_the_facade_parapet(self):
        # A ring of four decks around a 2x3 open court: each long deck is only
        # partly against its neighbours, and the middle of its court edge drops
        # the full building height. Every stretch over the court is guarded and
        # every deck keeps its source rectangle (no slivers).
        rooms = [room("north", [0, 0, 6, 1]), room("west", [0, 1, 2, 3]),
                 room("east", [4, 1, 2, 3]), room("south", [0, 4, 6, 1])]
        out, report = acs_roof.add_flat_roof_level(model(rooms))
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertEqual([d["rect"] for d in decks.values()], [r["rect"] for r in rooms])
        self.assertEqual(decks["roof_north"]["parapet_spans"], [{"edge": "S", "start_m": 2.0, "end_m": 4.0}])
        self.assertEqual(decks["roof_south"]["parapet_spans"], [{"edge": "N", "start_m": 2.0, "end_m": 4.0}])
        self.assertIn("E", decks["roof_west"]["walls"])
        self.assertIn("W", decks["roof_east"]["walls"])
        self.assertEqual(report["parapet_gaps"], [])
        self.assertAlmostEqual(report["parapet_length_m"], 2 * (6 + 5) + 2 * (2 + 3))
        # The parapets are real walls in the architectural model, not only data.
        arch = acs_arch.compile_architecture(out)
        roof_walls = [w for w in arch["walls"] if w["level_index"] == 1]
        court = [w for w in roof_walls if (w["axis"] == "x" and w["fixed"] in (1.0, 4.0) and w["u0"] >= 2 - 1e-9 and w["u1"] <= 4 + 1e-9)
                 or (w["axis"] == "z" and w["fixed"] in (2.0, 4.0) and w["u0"] >= 1 - 1e-9 and w["u1"] <= 4 + 1e-9)]
        self.assertAlmostEqual(sum(w["length_m"] for w in court), 2 + 2 + 3 + 3)
        self.assertTrue(all(w["height_m"]["value"] == 0.9 for w in court))

    def test_a_narrow_notch_is_guarded_without_a_sliver_deck(self):
        # A chat edit narrowed a room and left a 0.3 m notch. Cutting decks there
        # made a 0.42 m² sliver that the approval checker rejects as too small.
        rooms = [room("b", [9.7, 0, 6, 4.4]), room("corridor", [0, 4.4, 16, 1.4]),
                 room("lobby", [16, 0, 4, 5.8])]
        out, report = acs_roof.add_flat_roof_level(model(rooms))
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertEqual(len(decks), 3)
        self.assertEqual(decks["roof_corridor"]["rect"], [0, 4.4, 16, 1.4])
        self.assertEqual(decks["roof_corridor"]["parapet_spans"][-1]["edge"], "N")
        self.assertAlmostEqual(decks["roof_corridor"]["parapet_spans"][-1]["end_m"]
                               - decks["roof_corridor"]["parapet_spans"][-1]["start_m"], 0.3)
        self.assertEqual(decks["roof_lobby"]["parapet_spans"], [{"edge": "W", "start_m": 0.0, "end_m": 4.4}])
        self.assertIn("E", decks["roof_b"]["walls"])
        self.assertEqual(report["parapet_gaps"], [])

    def test_zones_centimetres_apart_are_one_roof(self):
        # Audit 2026-12-25: a warehouse's zones stood 1 to 11 cm apart, each with its own
        # parapet, so low walls ran down the middle of the roof.
        rooms = [room("rack", [0, 0, 30, 40]), room("aisle", [30.11, 0, 10, 40]), room("dock", [0, 40.01, 40.11, 9.99])]
        out, report = acs_roof.add_flat_roof_level(model(rooms))
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertEqual([d["rect"] for d in decks.values()], [r["rect"] for r in rooms])
        self.assertEqual(decks["roof_rack"]["walls"], ["N", "W"])
        self.assertEqual(decks["roof_aisle"]["walls"], ["N", "E"])
        self.assertEqual(decks["roof_dock"]["walls"], ["S", "W", "E"])
        self.assertFalse([d for d in decks.values() if d.get("parapet_spans")])
        self.assertAlmostEqual(report["parapet_length_m"], 40 + 9.99 + 40.11 + 9.99 + 40 + 40)
        # a light well wider than that keeps its four parapets
        rooms[1]["rect"] = [30.5, 0, 9.61, 40]
        _, wide = acs_roof.add_flat_roof_level(model(rooms))
        self.assertAlmostEqual(wide["parapet_length_m"], 40 + 9.99 + 40.11 + 9.99 + 40 + 9.61 + 30 + 40 + 40 + .5)

    def test_a_zone_inside_the_shell_has_no_deck_of_its_own(self):
        # The visitor's warehouse draws its shell as one room and its zones inside it: the roof
        # was laid twice, with a second parapet on the edges and more of them inside.
        shell = room("envelope", [0, 0, 60, 40])
        zones = [room("pick", [0, 0, 20.02, 40]), room("pack", [20.02, 10, 39.98, 30.03]), room("office", [50, 0, 10, 6])]
        for rooms in ([shell] + zones, zones + [shell]):
            out, report = acs_roof.add_flat_roof_level(model(rooms))
            decks = out["floors"]["roof"]["rooms"]
            self.assertEqual([(d["id"], sorted(d["walls"])) for d in decks], [("roof_envelope", ["E", "N", "S", "W"])])
            self.assertAlmostEqual(report["parapet_length_m"], 200)
            self.assertAlmostEqual(report["deck_area_m2"], 2400)
        # a zone that passes the shell keeps the part outside it, and nothing stands inside
        out, _ = acs_roof.add_flat_roof_level(model([shell, room("canopy", [55, 10, 10, 8])]))
        decks = {r["id"]: r for r in out["floors"]["roof"]["rooms"]}
        self.assertEqual(decks["roof_canopy"]["walls"], ["E"])
        self.assertEqual(decks["roof_canopy"]["parapet_spans"], [{"edge": "N", "start_m": 5.0, "end_m": 10.0}, {"edge": "S", "start_m": 5.0, "end_m": 10.0}])
        self.assertEqual(decks["roof_envelope"]["parapet_spans"], [{"edge": "E", "start_m": 0.0, "end_m": 10.0}, {"edge": "E", "start_m": 18.0, "end_m": 40.0}])

    def test_elevation_follows_the_storey_convention_or_sits_on_the_walls(self):
        tall = model([room("a", [0, 0, 5, 5])], wall_h=8, floor_height=3.2)
        out, _ = acs_roof.add_flat_roof_level(tall)
        self.assertAlmostEqual(out["levels"][-1]["elevation"], 8.15)
        explicit = model([room("a", [0, 0, 5, 5])])
        explicit["levels"] = [{"index": 0, "template": "g", "elevation": 0},
                              {"index": 1, "template": "g", "elevation": 4.2}]
        out, report = acs_roof.add_flat_roof_level(explicit)
        self.assertAlmostEqual(out["levels"][-1]["elevation"], 7.4)
        self.assertEqual(report["level_index"], 2)

    def test_refusals_are_explicit(self):
        out, _ = acs_roof.add_flat_roof_level(model([room("a", [0, 0, 5, 5])]))
        for bad, code in ((out, "ROOF_LEVEL_EXISTS"),
                          (model([]), "ROOF_TOP_LEVEL_HAS_NO_ROOMS"),
                          ({"levels": [], "floors": {}}, "ROOF_NO_OCCUPIED_LEVEL")):
            with self.assertRaises(ValueError) as caught:
                acs_roof.add_flat_roof_level(bad)
            self.assertEqual(str(caught.exception), code)
        with self.assertRaises(ValueError):
            acs_roof.add_flat_roof_level(model([room("a", [0, 0, 5, 5])]), parapet_h=5)

    def test_zero_parapet_is_an_open_deck(self):
        out, report = acs_roof.add_flat_roof_level(model([room("a", [0, 0, 5, 5])]), parapet_h=0)
        deck = out["floors"]["roof"]["rooms"][0]
        self.assertEqual(deck["walls"], "none")
        self.assertNotIn("wall_h", deck)
        self.assertEqual(report["parapet_length_m"], 0.0)

    def test_architecture_reports_a_default_unoccupied_roof(self):
        out, _ = acs_roof.add_flat_roof_level(model([room("a", [0, 0, 5, 5])]))
        roofs = acs_arch.compile_architecture(out, "bld_0", None, 0)["roofs"]
        self.assertEqual(len(roofs), 1)
        self.assertEqual((roofs[0]["source"], roofs[0]["occupied_floor"], roofs[0]["form"]),
                         ("system_default", False, "flat"))

    def test_review_measures_the_roof_separately_and_approves_the_compiled_artifact(self):
        for name, base in fixtures().items():
            with self.subTest(fixture=name):
                area = sum(r["rect"][2] * r["rect"][3] for l in base["levels"]
                           for r in base["floors"][l["template"]]["rooms"])
                roofed, report = acs_roof.add_flat_roof_level(base)
                # Programme measurements are identical with and without the roof.
                plain, with_roof = measure_plan(base)["metrics"], measure_plan(roofed)["metrics"]
                for key in ("level_count", "space_rect_area_m2"):
                    self.assertEqual(plain[key], with_roof[key], key)
                requirement = [{"id": "area", "metric": "building_target_area_m2", "expected": area,
                                "source": "requested", "evidence": str(area)}]
                brief = "Synthetic total canonical room area %s square metres." % area
                reviews = {}
                for label, candidate in (("plain", base), ("roofed", roofed)):
                    ws = PlanLockWorkspace(existing_geometry_verifier)
                    rev = ws.propose(candidate, brief=brief, requirements=requirement,
                                     expected_head=None, note="synthetic roof regression")
                    reviews[label] = (ws, rev, ws.review(rev.id))
                plain_review, roof_review = reviews["plain"][2], reviews["roofed"][2]
                self.assertTrue(roof_review["can_approve"], roof_review["issues"])
                self.assertEqual(roof_review["scopes"], plain_review["scopes"])
                self.assertEqual(roof_review["metrics"]["level_count"], len(base["levels"]))
                self.assertEqual(roof_review["metrics"]["space_rect_area_m2"], area)
                self.assertEqual(roof_review["metrics"]["roof_level_count"], 1)
                self.assertAlmostEqual(roof_review["metrics"]["roof_deck_rect_area_m2"],
                                       report["deck_area_m2"])
                self.assertEqual(plain_review["metrics"]["roof_level_count"], 0)
                ws, rev, _ = reviews["roofed"]
                ws.approve(rev.id, expected_head=rev.id, actor_label="synthetic-roof-test",
                           confirmed=True, acknowledge_concept_only=True)
                with tempfile.TemporaryDirectory() as folder:
                    target = os.path.join(folder, name + ".gltf")
                    compile_approved_baseline(ws, rev.id, target)
                    self.assertTrue(verify_compiled_artifact(target)["ok"])
                    with open(target, encoding="utf-8") as handle:
                        nodes = [n.get("name", "") for n in json.load(handle)["nodes"]]
                key = "F%d" % report["level_index"]
                roof_nodes = [n for n in nodes if n.split("|")[1:2] == [key]]
                self.assertTrue(any(n.startswith("FLOOR|%s|slab|" % key) for n in roof_nodes))
                walls = [n for n in roof_nodes if n.startswith("WALL|")]
                self.assertTrue(walls and all(n.split("|")[2].startswith("roof_") for n in walls))
                self.assertFalse([n for n in roof_nodes if n.split("|")[0] in ("DOOR", "WINDOW")])

    # ---- generation and editing journey -------------------------------------
    def test_default_roof_is_added_once_and_disclosed_as_a_system_default(self):
        src = model([room("a", [0, 0, 6, 5])])
        out, report, reason = acs_roof.with_default_roof(src)
        self.assertIsNone(reason)
        self.assertEqual(out["meta"]["acs_roof"],
                         {"schema": "acs.roof/1", "source": "system_default", "form": "flat",
                          "parapet_height_m": 0.9, "occupied_floor": False})
        again, report2, reason2 = acs_roof.with_default_roof(out)
        self.assertIs(again, out)
        self.assertEqual((report2, reason2), (None, "ROOF_LEVEL_EXISTS"))
        self.assertEqual(acs_roof.with_default_roof(model([]))[2], "ROOF_TOP_LEVEL_HAS_NO_ROOMS")

    def test_an_edit_keeps_the_automatic_roof_over_the_top_storey(self):
        before, _, _ = acs_roof.with_default_roof(model([room("a", [0, 0, 6, 5])]))
        edited = copy.deepcopy(before)
        edited["floors"]["g"]["rooms"][0]["rect"] = [0, 0, 9, 5]
        after = acs_roof.carry_auto_roof(before, edited)
        self.assertEqual(after["floors"]["roof"]["rooms"][0]["rect"], [0, 0, 9, 5])
        # Everything outside ``floors`` is unchanged, so room locks stay valid.
        outside = lambda m: {k: v for k, v in m.items() if k != "floors"}
        self.assertEqual(outside(after), outside(before))
        # A provider reply that silently dropped the roof gets it back.
        dropped = copy.deepcopy(edited)
        dropped["levels"] = dropped["levels"][:1]
        dropped["floors"].pop("roof")
        self.assertEqual(acs_roof.carry_auto_roof(before, dropped), after)

    def test_an_edit_never_re_adds_a_removed_roof_or_touches_an_authored_one(self):
        plain = model([room("a", [0, 0, 6, 5])])
        self.assertIs(acs_roof.carry_auto_roof(plain, plain), plain)
        authored, _ = acs_roof.add_flat_roof_level(plain)
        authored["levels"][-1].pop("auto")
        edited = copy.deepcopy(authored)
        edited["floors"]["g"]["rooms"][0]["rect"] = [0, 0, 9, 5]
        self.assertIs(acs_roof.carry_auto_roof(authored, edited), edited)
        self.assertTrue(acs_roof.is_auto_roof_template(acs_roof.with_default_roof(plain)[0], "roof"))
        self.assertFalse(acs_roof.is_auto_roof_template(authored, "roof"))

    def test_a_locked_room_does_not_block_an_edit_that_carries_the_roof(self):
        villa = fixtures()["villa"]
        roofed, _, _ = acs_roof.with_default_roof(villa)
        ws = PlanLockWorkspace(existing_geometry_verifier)
        first = ws.propose(roofed, brief="Synthetic lock regression.", requirements=[],
                           expected_head=None, note="synthetic")
        locked = ws.set_room_lock(("home", "living"), locked=True, expected_head=first.id)
        candidate = locked.model
        for template in ("home", "upper"):
            next(r for r in candidate["floors"][template]["rooms"] if r["id"] == "stairs")["rect"] = [8, 0, 5, 8]
        candidate = acs_roof.carry_auto_roof(locked.model, candidate)
        second = ws.propose(candidate, brief="Synthetic lock regression.", requirements=[],
                            expected_head=locked.id, note="synthetic edit")
        deck = next(r for r in second.model["floors"]["roof"]["rooms"] if r["id"] == "roof_stairs")
        self.assertEqual(deck["rect"], [8, 0, 5, 8])


    def test_a_strip_of_the_automatic_roof_is_not_a_room_too_small(self):
        """Live 2026-12-24: an upper storey 0.5 m short of a service corridor left 0.2 m² of open
        roof over it, and «مساحتها 0.2 م² صغيرة جداً» blocked the villa's approval."""
        import acs_validate
        ground = [room("hall", [0, 0, 6, 6]), room("service", [6, 0, 1.3, 6])]
        src = model(ground, levels=[{"index": 0, "template": "g"}, {"index": 1, "template": "u"}],
                    floors={"g": {"rooms": ground}, "u": {"rooms": [room("bed", [0, 0, 6, 5.5]), room("wc", [6, 0, 1.3, 5.5])]}})
        out, _, reason = acs_roof.with_default_roof(src)
        self.assertIsNone(reason)
        strips = [r for l in out["levels"] if l.get("kind") == "roof" for r in out["floors"][l["template"]]["rooms"]
                  if r["rect"][2] * r["rect"][3] < acs_validate.MIN_ROOM_AREA]
        self.assertTrue(strips, "the case has a strip")
        small = lambda b: [x for x in acs_validate.validate_building(b)[0] if "صغيرة جداً" in x]
        self.assertEqual(small(out), [])
        # A room of a storey that small is still an error, and so is one a plan draws on its roof.
        tiny = copy.deepcopy(out)
        tiny["floors"]["g"]["rooms"].append(room("speck", [10, 10, 0.5, 0.5]))
        self.assertEqual(len(small(tiny)), 1)
        drawn = copy.deepcopy(out)
        top = next(l["template"] for l in drawn["levels"] if l.get("kind") == "roof")
        drawn["floors"][top]["rooms"].append(room("speck", [10, 10, 0.5, 0.5]))
        self.assertEqual(len(small(drawn)), 1)


    def test_a_pipe_shaft_is_not_a_room_too_small(self):
        """Live 2026-12-28: four shafts of 0.85 x 0.95 m blocked the approval of a block of flats."""
        import acs_validate
        def small(**said):
            shaft = {**room("s1", [6, 0, 0.85, 0.95]), **said}
            b = model([room("hall", [0, 0, 6, 6]), {k: v for k, v in shaft.items() if v is not None}])
            return [x for x in acs_validate.validate_building(b)[0] if "صغيرة جداً" in x]
        for said in ({"role": "shaft"}, {"role": "service_duct"}, {"role": "riser"}, {"role": "منور خدمات"},
                     {"role": None, "name": "منور خدمات"}, {"role": None, "name": "شافت كهرباء"},
                     {"role": None, "name": "منور حمام ومطبخ"}, {"role": None, "name": "شافت سباكة وكهرباء"},
                     {"role": None, "name": "منور وسطي"}, {"role": None, "name": "شافت - الدور الأول"},
                     {"role": None, "name": "شافت كهرباء وماء"}, {"role": None, "name": "شافت وحدات التكييف"},
                     {"role": None, "name": "منور الواجهة"}, {"role": None, "name": "منور - شرقي"}, {"role": None, "name": "منور - مطبخ"}):
            self.assertEqual(small(**said), [], said)
            # and nobody walks into one: no door is asked of it, by its role or by its name
            shaft = {k: v for k, v in {**room("s1", [6, 0, 0.85, 0.95]), **said}.items() if v is not None}
            shaft.pop("doors", None)
            found = acs_validate.validate_building(model([room("hall", [0, 0, 6, 6]), shaft]))[0]
            self.assertFalse([x for x in found if "/s1]" in x and "بلا باب" in x], (said, found))
        # What people stand in is measured as before, whatever the shaft beside it is called, and so
        # is a lift, a stair, a court, and a shaft whose walls leave nothing between them.
        for said in ({"role": "store"}, {"role": "store", "name": "منور خدمات"}, {"role": "lift"}, {"role": "stairs"},
                     {"role": "courtyard"}, {"role": "shaft", "rect": [6, 0, 0.2, 0.95]},
                     {"role": "shaft", "rect": [6, 0, 0.25, 0.25]}, {"role": "void_store"}, {"role": "riser_cupboard"},
                     {"role": None, "name": "مغسلة المنور"}):
            self.assertEqual(len(small(**said)), 1, said)
        # A lift's or a stair's own shaft is the lift or the stair, and a shaft with a store is a store: each is entered.
        for name in ("شافت المصعد", "شافت الدرج", "منور المصعد", "منور الدرج", "منور ومخزن", "دكت ومخزن",
                     "منور و مخزن", "منور - مخزن", "منور و مطبخ", "منور وغرفة حارس", "منور خدمات ومخزن", "منور ومغسلة", "شافت ومصعد", "شافت كهرباء وغرفة حارس"):
            b = model([room("hall", [0, 0, 6, 6]), {"id": "s1", "name": name, "rect": [6, 0, 1.8, 1.8]}])
            found = acs_validate.validate_building(b)[0]
            self.assertTrue([x for x in found if "/s1]" in x and "بلا باب" in x], (name, found))
        # Its walls are the building's inner ones where the plan states them: 0.4 m between two of 0.15 m.
        b = model([room("hall", [0, 0, 6, 6]), {**room("s1", [6, 0, 0.4, 2.3]), "role": "shaft"}])
        b["meta"] = {**b.get("meta", {}), "exterior_wall_t": 0.4, "interior_wall_t": 0.15}
        self.assertFalse([x for x in acs_validate.validate_building(b)[0] if "صغيرة جداً" in x])


class RoofBoundaryRegressions(unittest.TestCase):
    def test_names_do_not_change_explicit_level_kind(self):
        for level in ({'template':'roof_office','name':'مكتب السطح'},
                      {'template':'g','kind':'ROOF'}, {'template':'roof','kind':'floor'}):
            self.assertFalse(acs_roof.is_roof_level(level),level)
        self.assertTrue(acs_roof.is_roof_level({'template':'ordinary','kind':'roof'}))
        b=model([room('roof_living',[0,0,5,5])]);b['floors']['roof_office']=b['floors'].pop('g');b['levels'][0]['template']='roof_office'
        self.assertIsNone(acs_roof.with_default_roof(b)[2])

    def test_top_is_canonical_elevation_and_roof_index_is_unique(self):
        b=model([room('high',[0,0,5,5])]);b['floors']['low']={'rooms':[room('low',[10,0,2,2])]}
        b['levels']=[{'index':-1,'template':'g','elevation':10},{'index':0,'template':'low','elevation':0}]
        roofed,report=acs_roof.add_flat_roof_level(b)
        self.assertEqual(report['elevation_m'],13.2)
        # the lower room beside it has its own roof first (at +3.15), so the main one is the second
        self.assertEqual(report['level_index'],2)
        self.assertEqual(roofed['floors'][report['template']]['rooms'][0]['rect'],[0,0,5,5])
        b['levels']=[{'index':-2,'template':'g','elevation':-8},{'index':-1,'template':'low','elevation':-3.8}]
        self.assertEqual(acs_roof.add_flat_roof_level(b)[1]['elevation_m'],-.6)

    def test_unknown_vertical_dimensions_remain_unknown_without_a_roof(self):
        for field in ('wall_h','floor_height'):
            b=model([room('a',[0,0,5,5])]);b[field]=None
            out,report,reason=acs_roof.with_default_roof(b)
            self.assertIs(out,b);self.assertIsNone(report)
            self.assertEqual(reason,'ROOF_HEIGHT_NOT_SPECIFIED')
            self.assertIsNone(out[field])

    def test_nullable_or_invalid_room_height_cannot_invent_a_roof(self):
        for height,reason in ((None,'ROOF_HEIGHT_NOT_SPECIFIED'),
                              ('not-a-height','ROOF_HEIGHT_INVALID'),
                              ({},'ROOF_HEIGHT_INVALID'),(-1,'ROOF_HEIGHT_INVALID'),
                              (float('inf'),'ROOF_HEIGHT_INVALID')):
            with self.subTest(height=height):
                b=model([room('a',[0,0,5,5])]);b['floors']['g']['rooms'][0]['wall_h']=height
                out,report,code=acs_roof.with_default_roof(b)
                self.assertIs(out,b);self.assertIsNone(report);self.assertEqual(code,reason)
                self.assertEqual(len(out['levels']),1)

    def test_unknown_or_invalid_level_vertical_values_have_explicit_reasons(self):
        for level in ({'index':None,'template':'g'},
                      {'index':0,'template':'g','elevation':None},
                      {'index':0,'template':'g','elevation':{}},
                      {'index':None,'template':'g','elevation':4.2}):
            with self.subTest(level=level):
                b=model([room('a',[0,0,5,5])]);b['levels']=[level]
                out,report,code=acs_roof.with_default_roof(b)
                self.assertIs(out,b);self.assertIsNone(report)
                self.assertIn(code,('ROOF_LEVEL_ELEVATION_NOT_SPECIFIED','ROOF_LEVEL_ELEVATION_INVALID'))
                self.assertEqual(out['levels'],[level])

    def test_chat_edit_cannot_restore_a_roof_removed_by_the_user(self):
        b=model([room('a',[0,0,5,5])]);removed=acs_roof.mark_roof_removed(b)
        candidate,_=acs_roof.add_flat_roof_level(b)
        for automatic in (True,False):
            candidate['levels'][-1]['auto']=automatic
            with self.assertRaisesRegex(ValueError,'^ROOF_PREFERENCE_CONFLICT$'):
                acs_roof.carry_auto_roof(removed,candidate)
        edited=copy.deepcopy(b);edited['floors']['g']['rooms'][0]['rect']=[0,0,6,5]
        result=acs_roof.carry_auto_roof(removed,edited)
        self.assertTrue(acs_roof.roof_removed_by_user(result))
        self.assertEqual(result['meta']['acs_roof'],removed['meta']['acs_roof'])
        self.assertNotIn('acs_roof',edited['meta'])

    def test_equal_elevation_tie_does_not_depend_on_array_order(self):
        b=model([room('a',[0,0,5,5])]);b['floors']['upper']={'rooms':[room('b',[10,0,3,3])]}
        b['levels']=[{'index':-2,'template':'g','elevation':0},{'index':7,'template':'upper','elevation':0}]
        first=acs_roof.add_flat_roof_level(b)[1]
        b['levels'].reverse();second=acs_roof.add_flat_roof_level(b)[1]
        self.assertEqual(first,second);self.assertEqual(first['level_index'],8)

    def test_remove_keeps_authored_instances_sharing_roof_template(self):
        before,_,_=acs_roof.with_default_roof(model([room('a',[0,0,5,5])]))
        authored={'index':2,'template':'roof','kind':'floor','elevation':7}
        before['levels'].append(authored)
        after=acs_roof.remove_auto_roof(before)
        self.assertEqual(after['levels'],[before['levels'][0],authored])
        self.assertEqual(after['floors']['roof'],before['floors']['roof'])

    def test_rebuild_keeps_authored_roof_sharing_old_template(self):
        before,_,_=acs_roof.with_default_roof(model([room('a',[0,0,5,5])]))
        candidate=copy.deepcopy(before);candidate['levels'][-1]['auto']=False
        candidate['floors']['roof']['rooms'][0]['name']='Authored roof'
        after=acs_roof.carry_auto_roof(before,candidate)
        self.assertEqual(after['levels'],candidate['levels'])
        self.assertEqual(after['floors']['roof'],candidate['floors']['roof'])
        self.assertFalse(acs_roof._auto_roof_levels(after))

    def test_long_admitted_ids_stay_bounded_unique_and_deterministic(self):
        from acs_plan_review import _structure
        b=model([room('a'*160,[0,0,5,5]),room('a'*159+'b',[5,0,5,5])])
        _structure(b);roofed,_=acs_roof.add_flat_roof_level(b);_structure(roofed)
        ids=[r['id'] for r in roofed['floors']['roof']['rooms']]
        self.assertEqual(len(set(ids)),2);self.assertTrue(all(len(r)<=160 for r in ids))
        self.assertEqual(roofed,acs_roof.add_flat_roof_level(b)[0])

    def test_partial_parapet_is_disclosed_in_revision_bound_projection(self):
        from acs_plan_projection import project
        b=model([room('bar',[0,0,4,2]),room('leg',[0,2,2,2])])
        roofed,report,_=acs_roof.with_default_roof(b)
        ws=PlanLockWorkspace(existing_geometry_verifier)
        rev=ws.propose(roofed,brief='Synthetic gap',requirements=[],expected_head=None,note='regression')
        p=project(rev.revision,report['level_index'])
        self.assertEqual(p['level_kind'],'roof');self.assertTrue(p['level_auto'])
        # The open stretch is now guarded by a parapet span, so no gap is left to disclose.
        self.assertEqual(p['roof_disclosure']['parapet_gaps'],[])
        self.assertIn('roof access',p['roof_disclosure']['not_verified'])
        changed=copy.deepcopy(roofed);changed['floors']['g']['rooms'][1]['rect']=[0,2,3,2]
        updated=acs_roof.carry_auto_roof(roofed,changed)
        self.assertEqual(updated['meta'],roofed['meta'])
        self.assertEqual(updated['levels'],roofed['levels'])
        self.assertEqual(updated['floors']['roof']['rooms'][0]['parapet_spans'],[{'edge':'S','start_m':3.0,'end_m':4.0}])

    def test_only_explicit_roof_instances_waive_occupied_room_door_light_needs(self):
        import acs_validate
        b=model([room('deck',[0,0,5,5])]);b['levels'][0]['kind']='roof'
        findings,_=acs_validate.validate_building(b)
        self.assertFalse(any('بلا باب' in x or 'بلا إنارة' in x for x in findings),findings)
        b['levels'].append({'index':1,'template':'g','kind':'floor'})
        findings,_,notes=acs_validate.review_building(b)
        self.assertTrue(any('بلا باب' in x for x in findings),findings)
        # A missing lighting point is a non-blocking note, never a repair error.
        self.assertFalse(any('بلا إنارة' in x for x in findings),findings)
        self.assertTrue(any('بلا إنارة' in n['message'] for n in notes),notes)

    def test_apartment_access_excludes_only_explicit_unoccupied_roof_instances(self):
        from acs_residential_access import issues, opening_collisions
        from acs_residential_layout import propose
        from test_residential_layout_fallback import program
        base=propose('عمارة دورين، كل دور شقتين. جهة الشارع: جنوب',program())
        self.assertEqual(issues(base),[])
        roofed,report=acs_roof.add_flat_roof_level(base)
        self.assertEqual(issues(roofed),[])
        self.assertEqual(existing_geometry_verifier(roofed)['scopes'],
                         {'topology':'PASS','vertical_circulation':'PASS'})
        # An explicit upper roof with a lower index cannot replace the occupied
        # ground storey's entrance roots; elevation and index need not be ordered.
        reindexed=copy.deepcopy(roofed);reindexed['levels'][-1]['index']=-1
        self.assertEqual(issues(reindexed),[])
        # Template names and inherited roof room IDs confer no exemption.
        occupied=copy.deepcopy(roofed);occupied['levels'][-1]['kind']='floor'
        self.assertTrue(any(i['room_ref'][0]==report['template'] for i in issues(occupied)))
        mixed=copy.deepcopy(roofed)
        mixed['levels'].append({'index':report['level_index']+1,
                                'template':report['template'],'kind':'floor'})
        self.assertTrue(any(i['room_ref'][0]==report['template'] for i in issues(mixed)))
        # A roof must not mask an actual apartment doorway disconnection.
        broken=copy.deepcopy(roofed)
        bedroom=next(r for r in broken['floors']['residential_2']['rooms']
                     if r.get('role')=='bedroom')
        bedroom['doors']=[]
        self.assertTrue(any(i['room_ref']==['residential_2',bedroom['id']]
                            for i in issues(broken)))
        # Geometric collision checks still apply to declared roof apertures.
        deck=roofed['floors'][report['template']]['rooms'][0]
        deck['doors']=[{'edge':'N','offset':1,'w':1,'h':2}]
        deck['windows']=[{'edge':'N','offset':1,'w':1,'h':1,'sill':.5}]
        self.assertTrue(any(i['room_ref']==[report['template'],deck['id']]
                            for i in opening_collisions(roofed)))

    def test_unvalidated_roof_caveats_remain_unknown_instead_of_crashing_projection(self):
        b,_=acs_roof.add_flat_roof_level(model([room('a',[0,0,5,5])]))
        r=b['floors']['roof']['rooms'][0]
        for invalid in ('not-an-array',[None],[{'edge':'N','open_length_m':'invented'}]):
            r['roof_provenance']['parapet_gaps']=invalid
            result=acs_roof.roof_disclosure(b,b['levels'][-1])
            self.assertEqual(result['gap_coverage'],'NOT_VERIFIED')
            self.assertEqual(result['parapet_gaps'],[])

    def test_pdf_titles_use_explicit_projection_kind_not_room_prefix(self):
        # Round 5: the sheets' one title is Arabic (acs_plan_drafting.level_title_ar); the
        # English «Roof deck, unoccupied - Level 2» is gone. The level's kind decides it.
        from acs_plan_drafting import level_title_ar
        levels=[{'index':0},{'index':1},{'index':2,'kind':'roof'}]
        self.assertEqual(level_title_ar({'index':1,'template':'roof_office'},1,levels),'مخطط الدور الأول')
        self.assertEqual(level_title_ar(levels[2],2,levels),'مخطط السطح')

    def test_compiler_carries_exact_level_kind_in_scene_metadata(self):
        import acs_compiler
        b=model([room('roof_office',[0,0,5,5])]);b['levels'][0]['elevation']=-3.8
        b['levels'].append({'index':7,'template':'g','elevation':4.2,'kind':'roof'})
        with tempfile.TemporaryDirectory() as folder:
            target=os.path.join(folder,'kind.gltf');acs_compiler.compile_building(b,target)
            with open(target) as f:g=json.load(f)
        levels=g['scenes'][0]['extras']['acs_levels']
        # 3 m walls under a roof 8 m up go on up to it: the storey says where its ceiling is.
        self.assertEqual(levels,[{'index':0,'kind':None,'template':'g','elevation_m':-3.8,'clear_height_m':3.0},
                                 {'index':7,'kind':'roof','template':'g','elevation_m':4.2}])


if __name__ == "__main__":
    unittest.main(verbosity=1)
