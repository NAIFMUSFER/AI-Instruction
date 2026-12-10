#!/usr/bin/env python3
"""Clear internal room sizes by default (owner decision 2026-12-01, acs_room_dimensions).

«Please use clear internal dimensions by default throughout ACS. If I specify a
kitchen as 5.75 × 5.50 m, I expect those exact dimensions between the finished
inside faces of the walls. Use wall centrelines only when explicitly requested,
and label them clearly. If the requested clear size cannot fit within the
building footprint, show me the proposed size and ask for approval before
reducing it.»

The owner's approved villa (tests/remediation/fixtures/geometry/owner_villa_plan.json,
V1 of 9a8c6ede) drew his written sizes on the wall centrelines: its kitchen is
5.55 × 5.30 clear. Its stored geometry is never changed; its labels give the
clear size, its review says what he asked against what is built, and a new
version grown to his sizes is offered. Offline and deterministic: no provider
call, no network, nothing written outside a temporary SQLite store.
"""
from __future__ import annotations

import copy
import json
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))

import acs_brief_check as BC  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402

FIXTURE = ROOT / "tests" / "remediation" / "fixtures" / "geometry" / "owner_villa_plan.json"
# The owner's own words for his villa, as the engineering review quotes them (2026-11-30).
BRIEF = ("فيلا دور أرضي على أرض 30.10 × 28.48 م، والارتدادات 2 م.\n"
         "مجلس 7.60 × 5.50\nطعام 6.80 × 4.00\nصالة 6.00 × 7.20\nمطبخ 5.75 × 5.50\n"
         "غرفتا نوم 4.00 × 5.50 لكل غرفة\nغرفة نوم ماستر 4.12 × 7.50 مع ملابس وحمام")


def villa():
    return json.loads(FIXTURE.read_text(encoding="utf-8"))


def room(model, rid, template="level_0"):
    return next(r for r in model["floors"][template]["rooms"] if r["id"] == rid)


def rows(brief=BRIEF):
    return BC.extract(brief)


def two_bedrooms(width=3.92):
    """The villa with its second bedroom 8 cm narrower than the first: 3.72 × 5.3 clear
    beside 3.8 × 5.3, the rooms of one row («غرفتا نوم 4.00 × 5.50 لكل غرفة»)."""
    model = villa()
    room(model, "level_0_bedroom_2")["rect"][2] = width
    return model


def bedrooms_row(sized=None):
    return next(r for r in (sized if sized is not None else rows()) if r.get("family") == "bedroom" and not r.get("master"))


class Convention(unittest.TestCase):
    """Clear by default; centreline only when the owner says so, in Arabic or English."""

    def test_a_plain_size_is_clear(self):
        for text in ("مطبخ 5.75 × 5.50", "kitchen 5.75 x 5.50", "مقاسات صافية", "المطبخ ٥٫٧٥ × ٥٫٥٠ م"):
            self.assertEqual(RD.basis_of(text), RD.CLEAR, text)

    def test_the_owners_centreline_words(self):
        for text in ("مطبخ 5.75 × 5.50 محوري", "المقاسات محورية", "مقاسها محوريًا", "من محور الجدار",
                     "من محاور الجدران", "من منتصف الجدار", "على المحاور", "measured centreline",
                     "centre line sizes", "center-line", "to the wall axis", "dimensions c/c"):
            self.assertEqual(RD.basis_of(text), RD.CENTRELINE, text)

    def test_a_negated_centreline_word_is_clear(self):
        for text in ("المقاسات ليست محورية", "مقاس غير محوري", "not centreline", "صافية بدل محورية"):
            self.assertEqual(RD.basis_of(text), RD.CLEAR, text)

    def test_vowel_marks_and_arabic_digits_are_read(self):
        self.assertEqual(RD.basis_of("مِحْوَرِيّ"), RD.CENTRELINE)
        self.assertEqual(RD.fold("٥٫٧٥ × ٥٫٥٠"), "5.75 × 5.50")

    def test_a_size_takes_its_own_line_else_a_sentence_about_the_sizes(self):
        text = "مطبخ 5.75 × 5.50\nمجلس 7.60 × 5.50 محوري"
        self.assertEqual(RD.size_basis(text, 0), RD.CLEAR)
        self.assertEqual(RD.size_basis(text, RD.plain(text).index("مجلس")), RD.CENTRELINE)
        said = "مطبخ 5.75 × 5.50. المقاسات المكتوبة على محاور الجدران."
        self.assertEqual(RD.size_basis(said, 0), RD.CENTRELINE)

    def test_the_brief_rows_record_their_basis(self):
        sizes = [r for r in rows() if r["metric"] == "stated_room_size_m"]
        self.assertEqual({r["basis"] for r in sizes}, {"clear"})
        centre = [r for r in rows(BRIEF + "\nالمقاسات من محور الجدار.") if r["metric"] == "stated_room_size_m"]
        self.assertEqual({r["basis"] for r in centre}, {"centreline"})
        self.assertEqual(len(sizes), len(centre))

    def test_a_chat_edit_that_changes_only_the_basis_is_followed(self):
        """Review 30: «اجعل المطبخ 5.75 × 5.50 م على محاور الجدران» of his clear 5.75 × 5.50
        kitchen kept the clear row and listed no change, the numbers being equal."""
        model, kitchen = villa(), "brief-room-size-m-4"
        row = lambda rs: next(r for r in rs if r["id"] == kitchen)
        mismatch = lambda rs, brief: [f["message"] for f in BC.check(model, rs, brief)[0] if f.get("requirement_id") == kitchen]
        self.assertEqual(row(rows())["basis"], "clear")
        self.assertTrue(mismatch(rows(), BRIEF), "drawn on the centrelines: 5.55 × 5.30 clear")
        brief, after, changes = BC.follow_chat_request(model, model, BRIEF, rows(), "اجعل المطبخ ٥٫٧٥ × ٥٫٥٠ م على محاور الجدران")
        self.assertEqual(changes, [("مقاس المطبخ", "5.75 × 5.5 م صافٍ بين الوجوه الداخلية للجدران", "5.75 × 5.5 م على محاور الجدران")])
        self.assertEqual((row(after)["sides"], row(after)["basis"], row(after)["source_id"]), ([5.75, 5.5], "centreline", "chat:edit"))
        self.assertEqual(mismatch(after, brief), [], "his centreline size is what is drawn")
        # Back to clear, in words: the same numbers, the basis follows.
        again, clear, changes = BC.follow_chat_request(model, model, brief, after, "اجعل المطبخ 5.75 × 5.50 م صافي بين التشطيبات")
        self.assertEqual(changes, [("مقاس المطبخ", "5.75 × 5.5 م على محاور الجدران", "5.75 × 5.5 م صافٍ بين الوجوه الداخلية للجدران")])
        self.assertEqual(row(clear)["basis"], "clear")
        self.assertTrue(mismatch(clear, again))
        # The same numbers with no basis said, or the basis it has, change nothing.
        for request in ("اجعل المطبخ 5.75 × 5.50 م", "اجعل المطبخ 5.75 × 5.50 م بارتفاع صافي 3 م"):
            self.assertEqual(BC.follow_chat_request(model, model, brief, after, request)[2], [], request)
        self.assertEqual(BC.follow_chat_request(model, model, BRIEF, rows(), "اجعل المطبخ 5.75 × 5.50 م صافيًا")[2], [])

    def test_labels(self):
        self.assertEqual(RD.size_label(5.75, 5.5), "5.75 × 5.50")
        self.assertEqual(RD.size_label(5.75, 5.5, RD.CENTRELINE), "محوري 5.75 × 5.50")
        self.assertEqual(RD.said_label(5.55, 5.3), "5.55 × 5.30 صافيًا")


class ClearSize(unittest.TestCase):
    """Between the finished inside faces of the walls, from the model's own walls."""

    def test_the_owners_kitchen_is_5_55_by_5_30_clear(self):
        model = villa()
        self.assertEqual(model["wall_t"], 0.2)
        w, d = RD.clear_room_size(room(model, "level_0_kitchen_1"), model)
        self.assertEqual((round(w, 3), round(d, 3)), (5.55, 5.3))
        self.assertEqual(tuple(round(v, 3) for v in RD.clear_sizes(model)[("level_0", "level_0_kitchen_1")]),
                         (5.55, 5.3))

    def test_mixed_wall_thicknesses(self):
        model = villa()
        kitchen = room(model, "level_0_kitchen_1")
        model["meta"]["exterior_wall_t"] = 0.3            # its north and west walls are outside
        model["meta"]["interior_wall_t"] = 0.1            # its east and south walls face rooms
        w, d = RD.clear_room_size(kitchen, model)
        self.assertEqual((round(w, 3), round(d, 3)), (round(5.75 - 0.15 - 0.05, 3), round(5.5 - 0.15 - 0.05, 3)))
        kitchen["wall_t"] = 0.25                          # a room's own walls state theirs
        w, d = RD.clear_room_size(kitchen, model)
        self.assertEqual((round(w, 3), round(d, 3)), (5.5, 5.25))
        self.assertEqual(RD.thicknesses(model, room=kitchen), {"exterior": 0.25, "interior": 0.25, "finish": 0.0})

    def test_finishes_and_explicit_thicknesses(self):
        walls = {"N": "exterior", "S": "interior", "E": "interior", "W": None}
        t = {"exterior": 0.3, "interior": 0.1, "finish": 0.015}
        w, d = RD.clear_from_rect(6.0, 5.0, walls, t)
        self.assertAlmostEqual(w, 6.0 - 0.05 - 0.015)
        self.assertAlmostEqual(d, 5.0 - 0.15 - 0.015 - 0.05 - 0.015)
        self.assertEqual(tuple(round(v, 6) for v in RD.centreline_size(w, d, walls, t)), (6.0, 5.0))

    def test_an_open_edge_is_not_reduced(self):
        model = villa()
        kitchen = room(model, "level_0_kitchen_1")
        kitchen["walls"] = ["N", "S", "E"]                # no wall on its outer west side
        w, d = RD.clear_room_size(kitchen, model)
        self.assertEqual((round(w, 3), round(d, 3)), (5.65, 5.3))

    def test_a_clear_size_becomes_the_rectangle_the_geometry_needs(self):
        self.assertEqual(RD.rect_for_clear(2.0, 2.0, 5.75, 5.5, villa()), [2.0, 2.0, 5.95, 5.7])
        model = villa()
        kitchen = room(model, "level_0_kitchen_1")
        kitchen["rect"] = RD.rect_for_clear(2.0, 2.0, 5.75, 5.5, model)
        self.assertEqual(tuple(round(v, 3) for v in RD.clear_room_size(kitchen, model)), (5.75, 5.5))

    def test_quick_generation_plans_the_stated_size_plus_the_wall(self):
        # Its planner, free size fit and fallback draw a stated clear size as this rectangle;
        # a size said centreline is drawn as it is (acs_floor_program.rect_target).
        self.assertEqual(tuple(round(v, 6) for v in RD.stated_rect(5.75, 5.5)), (5.95, 5.7))
        self.assertEqual(RD.stated_rect(5.75, 5.5, RD.CENTRELINE), (5.75, 5.5))
        self.assertEqual(tuple(round(v, 6) for v in RD.stated_rect(4, 4.5, RD.CLEAR, 0.25)), (4.25, 4.75))
        import acs_floor_program as F
        self.assertEqual(F.rect_target(4, 4.5), [4.2, 4.7])
        self.assertEqual(F.rect_target(4, 4.5, "centreline"), [4.0, 4.5])

    def test_the_brief_check_measures_here(self):
        model = villa()
        for r in model["floors"]["level_0"]["rooms"]:
            self.assertEqual(BC.clear_room_size(r, model),
                             tuple(round(v, 4) for v in RD.clear_sizes(model)[("level_0", r["id"])]), r["id"])

    def test_a_bay_wider_than_half_its_wall_keeps_the_clear_size(self):
        # A bay's mouth is no wall (the sheets will leave it open, nor fill it as the
        # building's envelope): on the majlis's 7.6 m south wall a 5 m mouth leaves
        # 2.6 m drawn, under half the edge, which would make the edge "open" and the
        # room 0.1 m deeper. Its clear size stays the rectangle's (owner rule: clear
        # sizes): the mouth counts as walled. The drawing is patched here as it will be.
        from unittest import mock

        import acs_plan_drafting as DRAFT
        import acs_room_shape as RS
        model = villa()
        majlis = room(model, "level_0_majlis_1")                  # [2.0, 19.7, 7.6, 5.5], south wall at z 25.2
        majlis["windows"] = []
        majlis["bays"] = [{"id": "majlis_bay", "edge": "S", "kind": "polygon3", "offset": 3.8, "width": 5.0,
                           "depth": 0.8}]
        self.assertEqual(RS.check_room(majlis, 0.2), [])
        real = DRAFT._wall_pieces

        def without_mouth(model_, rooms, snap, offsets=None):
            out = []
            for piece in real(model_, rooms, snap, offsets):
                if piece["axis"] == "x" and abs(piece["fixed"] - 25.2) < 1e-6 and piece["room"] == majlis["id"]:
                    out += [dict(piece, u0=a, u1=b) for a, b in ((piece["u0"], 3.3), (8.3, piece["u1"])) if b > a]
                else:
                    out.append(piece)
            return out

        real_envelope = DRAFT._envelope_pieces

        def envelope_without_mouth(*args, **kwargs):
            return [piece for piece in real_envelope(*args, **kwargs)
                    if not (piece["axis"] == "x" and abs(piece["fixed"] - 25.2) < 1e-6
                            and piece["u0"] < 8.3 and piece["u1"] > 3.3)]

        with mock.patch.object(DRAFT, "_wall_pieces", without_mouth), \
                mock.patch.object(DRAFT, "_envelope_pieces", envelope_without_mouth):
            rooms, snap = model["floors"]["level_0"]["rooms"], DRAFT._Snap()
            pieces = without_mouth(model, rooms, snap)
            runs = DRAFT._merge_runs(pieces + envelope_without_mouth(model, {"template": "level_0"}, rooms, pieces, snap))
            self.assertLess(DRAFT._coverage_fraction(runs, "x", 25.2, 2.0, 9.6), 0.5)
            self.assertEqual(tuple(round(v, 3) for v in RD.clear_room_size(majlis, model)), (7.4, 5.3))
            self.assertEqual(tuple(round(v, 3) for v in RD.clear_sizes(model)[("level_0", majlis["id"])]), (7.4, 5.3))
            bare = copy.deepcopy(model)
            room(bare, majlis["id"])["bays"] = []
            self.assertEqual(tuple(round(v, 3) for v in RD.clear_room_size(room(bare, majlis["id"]), bare)), (7.4, 5.4),
                             "without the bay's nominal wall the same drawn wall would leave the edge open")
        self.assertEqual(tuple(round(v, 3) for v in RD.clear_room_size(majlis, model)), (7.4, 5.3))

    def test_a_room_in_no_floor_is_measured_by_its_own_walls(self):
        self.assertEqual(RD.clear_room_size({"id": "x", "rect": [0, 0, 4, 3]}, {"wall_t": 0.2, "floors": {}}),
                         (3.8, 2.8))


class TheVilla(unittest.TestCase):
    """The approved villa: geometry kept, the truth said, a new version offered."""

    def setUp(self):
        self.model = villa()
        self.rows = rows()

    def test_the_review_says_asked_against_built_for_the_kitchen(self):
        blocking, _ = BC.check(self.model, self.rows, BRIEF)
        said = " ".join(i["message"] for i in blocking)
        self.assertIn("طلبتَ 5.75 × 5.5 م صافٍ بين الوجوه الداخلية للجدران", said)
        self.assertIn("«مطبخ» 5.55 × 5.3 م صافيًا", said)

    def test_the_rooms_each_stated_size_names(self):
        paired = {row["label"]: [r["id"] for _, r in rooms] for row, rooms in RD.size_targets(
            self.model, [r for r in self.rows if r["metric"] == "stated_room_size_m"])}
        self.assertEqual(paired["مقاس المطبخ"], ["level_0_kitchen_1"])
        self.assertEqual(paired["مقاس غرفة النوم الرئيسية"], ["level_0_master_1"])
        self.assertEqual(sorted(paired["مقاس غرفة النوم"]), ["level_0_bedroom_1", "level_0_bedroom_2"])

    def test_a_new_version_grows_the_depths_and_proposes_the_widths(self):
        """Inside the 2 m setbacks the villa can take +0.20 m of depth for every stated
        room, not of width (its north row would pass the east setback by 0.77 m)."""
        before = copy.deepcopy(self.model)
        grown, sized, notes = RD.enlarge(self.model, self.rows, BRIEF)
        self.assertEqual(self.model, before, "the stored version is never changed")
        from acs_plan_review import _geometry
        self.assertEqual(_geometry(grown)[0], [])
        kitchen = RD.clear_sizes(grown)[("level_0", "level_0_kitchen_1")]
        self.assertEqual((round(kitchen[0], 3), round(kitchen[1], 3)), (5.55, 5.5), "depth kept, width proposed")
        for stair in ("level_0_stair_w", "level_0_stair_ne"):
            self.assertEqual(room(grown, stair)["rect"][2:], room(before, stair)["rect"][2:], "stairs keep their size")
        site = grown["site"]
        x1 = max(r["rect"][0] + r["rect"][2] for r in grown["floors"]["level_0"]["rooms"])
        z1 = max(r["rect"][1] + r["rect"][3] for r in grown["floors"]["level_0"]["rooms"])
        self.assertLessEqual(x1, site["w"] - site["setbacks_m"]["E"] + 1e-6)
        self.assertLessEqual(z1, site["d"] - site["setbacks_m"]["S"] + 1e-6)
        proposed = {r["label"]: r for r in sized if r.get("proposed")}
        self.assertEqual(proposed["مقاس المطبخ"]["proposed"], [5.55, 5.5])
        self.assertIn("لا يتسع", proposed["مقاس المطبخ"]["proposed_reason"])
        self.assertTrue(any("العروض" in n for n in notes))
        blocking, _ = BC.check(grown, sized, BRIEF)
        kitchen_row = next(r for r in sized if r.get("family") == "kitchen")
        said = next(i["message"] for i in blocking if i["requirement_id"] == kitchen_row["id"])
        self.assertTrue(said.startswith("مقاس مقترح — "), said)
        self.assertIn("وافق على المقاس المقترح", said)

    def test_rooms_with_no_stated_size_never_shrink(self):
        grown, _, _ = RD.enlarge(self.model, self.rows, BRIEF)
        for r in self.model["floors"]["level_0"]["rooms"]:
            g = room(grown, r["id"])
            self.assertGreaterEqual(g["rect"][2] + 1e-6, r["rect"][2], r["id"])
            self.assertGreaterEqual(g["rect"][3] + 1e-6, r["rect"][3], r["id"])

    def test_where_it_fits_every_stated_size_is_kept(self):
        roomy = copy.deepcopy(self.model)
        roomy["site"]["w"], roomy["site"]["d"] = 40.0, 40.0
        grown, sized, notes = RD.enlarge(roomy, self.rows, BRIEF)
        self.assertEqual([r["label"] for r in sized if r.get("proposed")], [], notes)
        self.assertEqual([i for i in BC.check(grown, sized, BRIEF)[0]
                          if i["requirement_id"] in {r["id"] for r in sized}], [])
        kitchen = RD.clear_sizes(grown)[("level_0", "level_0_kitchen_1")]
        self.assertEqual((round(kitchen[0], 3), round(kitchen[1], 3)), (5.75, 5.5))

    def test_no_growth_keeps_the_geometry_and_proposes_every_short_size(self):
        same, sized, _ = RD.enlarge(self.model, self.rows, BRIEF, grow=False)
        self.assertEqual(same["floors"], self.model["floors"])
        self.assertEqual(len([r for r in sized if r.get("proposed")]), 6)


class DesignerProposals(unittest.TestCase):
    """The designer's «مقاس مقترح» rides on the owner's own row; approval waits for him."""

    def test_a_proposed_size_is_put_on_its_row_and_said_as_such(self):
        model = villa()
        model["meta"]["room_sizes"] = [{"room_id": "level_0_kitchen_1", "stated": [5.75, 5.5],
                                        "quote": "مطبخ 5.75 × 5.50", "basis": "clear",
                                        "proposed": [5.55, 5.3], "reason": "الارتداد الشرقي 2 م"}]
        sized = RD.proposals(model, rows())
        self.assertNotIn("room_sizes", model["meta"])
        kitchen = next(r for r in sized if r.get("family") == "kitchen")
        self.assertEqual((kitchen["proposed"], kitchen["proposed_reason"]), ([5.55, 5.3], "الارتداد الشرقي 2 م"))
        blocking, _ = BC.check(model, sized, BRIEF)
        said = next(i["message"] for i in blocking if i["requirement_id"] == kitchen["id"])
        self.assertTrue(said.startswith("مقاس مقترح — "))
        self.assertIn("المقترح 5.55 × 5.3 م صافٍ بين الوجوه الداخلية للجدران", said)
        self.assertIn("السبب: الارتداد الشرقي 2 م", said)

    def test_a_kept_size_within_five_centimetres_needs_nothing(self):
        model = villa()
        kitchen = room(model, "level_0_kitchen_1")
        kitchen["rect"][2:] = [5.99, 5.66]               # 5.79 × 5.46 clear: within ±0.05 m
        row = next(r for r in rows() if r.get("family") == "kitchen")
        self.assertNotIn(row["id"], {i["requirement_id"] for i in BC.check(model, rows(), BRIEF)[0]})
        kitchen["rect"][2:] = [6.01, 5.7]                 # 5.81 clear: 6 cm over
        self.assertIn(row["id"], {i["requirement_id"] for i in BC.check(model, rows(), BRIEF)[0]})


class RoomsOfSeveralSizes(unittest.TestCase):
    """Launch test round 2 (A-102): the flats of a floor are seldom one size. A row whose
    rooms differ («مطبخ 3.5 × 3 في كل شقة» drawn 3.5 × 2.8 in one flat and 3.56 × 2.8 in its
    neighbour) had no one size to propose: its note blocked approval, said «اقترحناها
    لاعتمادك», and offered nothing free to press. Every size its rooms have is proposed,
    and his acceptance keeps each of them."""
    BOTH = "3.72 × 5.3 م و3.8 × 5.3 م صافٍ بين الوجوه الداخلية للجدران"

    def test_every_size_the_rooms_have_is_proposed(self):
        model = two_bedrooms()
        same, sized, _ = RD.enlarge(model, rows(), BRIEF, grow=False)
        self.assertEqual(same["floors"], model["floors"])
        row = bedrooms_row(sized)
        self.assertEqual((row["proposed"], row["proposed_also"]), ([3.72, 5.3], [[3.8, 5.3]]))
        said = next(i["message"] for i in BC.check(model, sized, BRIEF)[0] if i["requirement_id"] == row["id"])
        self.assertTrue(said.startswith("مقاس مقترح — "))
        self.assertIn("المقترح " + self.BOTH + ".", said)
        carried = bedrooms_row(RD.generated_proposals(model, rows(), BRIEF))
        self.assertEqual((carried["proposed"], carried["proposed_also"]), ([3.72, 5.3], [[3.8, 5.3]]))
        self.assertEqual(carried["sides"], [4.0, 5.5], "the row stays his until he accepts")

    def test_the_design_value_is_each_size_smallest_first(self):
        row = bedrooms_row()
        self.assertEqual(BC.design_value(two_bedrooms(), row, BRIEF), [[3.72, 5.3], [3.8, 5.3]])
        self.assertEqual(BC.shown(row, [[3.72, 5.3], [3.8, 5.3]]), self.BOTH)

    def test_rooms_of_one_size_are_proposed_as_one(self):
        row = bedrooms_row(RD.enlarge(villa(), rows(), BRIEF, grow=False)[1])
        self.assertEqual(row["proposed"], [3.8, 5.3])
        self.assertNotIn("proposed_also", row)
        self.assertEqual(BC.design_value(villa(), bedrooms_row(), BRIEF), [3.8, 5.3])
        # Rooms within ±0.05 m of one another share a size.
        self.assertEqual(BC.design_value(two_bedrooms(3.96), bedrooms_row(), BRIEF), [3.8, 5.3])

    def test_the_sizes_he_accepted_are_kept_and_a_third_is_his_to_decide_again(self):
        row = dict(bedrooms_row(), sides=[3.72, 5.3], accepted=[[3.8, 5.3]])
        short = lambda model, r: [i["requirement_id"] for i in BC.check(model, [r], BRIEF)[0]]
        self.assertEqual(short(two_bedrooms(), row), [])
        self.assertEqual(RD.size_findings(two_bedrooms(), [row], BRIEF), [])
        self.assertEqual(bedrooms_row(RD.enlarge(two_bedrooms(), [row], BRIEF)[1]).get("proposed"), None)
        self.assertEqual(short(two_bedrooms(3.6), row), [row["id"]])                 # 3.4 clear: neither size
        self.assertEqual(short(two_bedrooms(), dict(row, accepted=[])), [row["id"]])  # one size alone is not both
        self.assertEqual(short(two_bedrooms(), dict(row, accepted="3.8 × 5.3")), [row["id"]])

    def test_a_room_at_the_stated_size_beside_one_that_is_not(self):
        model = villa()
        room(model, "level_0_bedroom_1")["rect"][2:] = [4.2, 5.7]        # 4 × 5.5 clear, as he stated
        row = bedrooms_row(RD.enlarge(model, rows(), BRIEF, grow=False)[1])
        self.assertEqual((row["proposed"], row["proposed_also"]), ([3.8, 5.3], [[4.0, 5.5]]))
        kept = dict(bedrooms_row(), sides=[3.8, 5.3], accepted=[[4.0, 5.5]])
        self.assertEqual(BC.check(model, [kept], BRIEF)[0], [])

    def test_a_new_size_asked_in_the_chat_replaces_them_all(self):
        row = dict(bedrooms_row(), sides=[3.72, 5.3], accepted=[[3.8, 5.3]], proposed_also=[[3.8, 5.3]])
        model = two_bedrooms()
        _, after, changes = BC.follow_chat_request(model, model, BRIEF, [row], "غرفتا نوم 4.5 × 5.5 لكل غرفة")
        self.assertEqual(len(changes), 1)
        self.assertEqual(after[0]["sides"], [4.5, 5.5])
        self.assertFalse({"accepted", "proposed_also"} & set(after[0]))


class _Service(unittest.TestCase):
    """A project holding MODEL with the brief's rows, through the real service."""
    MODEL = staticmethod(villa)

    def setUp(self):
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        from test_connected_workspace import ACTOR, PROJECT
        import acs_workspace_service as S
        self.S, self.actor, self.project = S, ACTOR, PROJECT
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        db = SQLitePlanStore(Path(self.tmp.name) / "plans.sqlite3")
        db.create_project(PROJECT, owner_id=ACTOR)
        self.store = SQLitePlanStoreAdapter(db)
        ws = S.workspace(self.store, PROJECT, ACTOR)
        revision = ws.propose(self.MODEL(), brief=BRIEF, requirements=rows(), expected_head=None, note="the owner's villa")
        self.store.save_revision(PROJECT, actor_id=ACTOR, revision=revision, expected_head=None)
        self.head = revision.id

    def view(self, rid=None):
        return self.S.view(self.store, self.project, self.actor, rid)


class SeveralSizesInTheReview(_Service):
    """A-102 through the real service: the note of a row whose rooms differ has his free choice."""
    MODEL = staticmethod(two_bedrooms)

    def sized(self, shown):
        return {f["requirement_id"]: f for f in shown["review_findings"] if f.get("room_size")}

    def test_he_accepts_the_sizes_his_rooms_have(self):
        row = bedrooms_row()
        finding = self.sized(self.view())[row["id"]]
        self.assertEqual((finding["room_size"], finding.get("accept_design_value")), ("short", True))
        out = self.S.accept_design_value(self.store, self.project, self.actor, {
            "action": "accept_design_value", "expected_head": self.head, "requirement_id": row["id"],
            "confirmed": True})
        after = self.view(out["head"])
        self.assertNotIn(row["id"], self.sized(after))
        now = next(r for r in after["requirements"] if r["id"] == row["id"])
        self.assertEqual((now["sides"], now["accepted"], now["expected"], now["source_id"]),
                         ([3.72, 5.3], [[3.8, 5.3]], 19.72, "review:owner"))
        self.assertEqual(now["shown"], RoomsOfSeveralSizes.BOTH)
        self.assertIn("قرار المالك في المراجعة (بدل 4 × 5.5 م", after["brief"])
        self.assertIn("مقاس غرفة النوم: " + RoomsOfSeveralSizes.BOTH, after["brief"])
        self.assertEqual(self.S.workspace(self.store, self.project, self.actor).get(out["head"]).model, two_bedrooms(),
                         "the geometry he accepted is the version's own")
        with self.assertRaises(Exception):          # met now: nothing more to accept
            self.S.accept_design_value(self.store, self.project, self.actor, {
                "action": "accept_design_value", "expected_head": out["head"], "requirement_id": row["id"],
                "confirmed": True})

    def test_a_version_grown_to_his_sizes_proposes_what_is_left_and_he_accepts_it(self):
        out = self.S.clear_sizes_version(self.store, self.project, self.actor, {
            "action": "clear_sizes_version", "expected_head": self.head, "confirmed": True})
        shown = self.view(out["head"])
        sized = self.sized(shown)
        self.assertTrue(sized and all(f["room_size"] == "proposed" and f.get("accept_design_value") for f in sized.values()),
                        "every size «اقترحناها لاعتمادك» has its acceptance")
        row = bedrooms_row()
        self.assertIn("المقترح 3.72 × 5.5 م و3.8 × 5.5 م صافٍ", sized[row["id"]]["message"])
        head = out["head"]
        for rid in list(sized):
            head = self.S.accept_design_value(self.store, self.project, self.actor, {
                "action": "accept_design_value", "expected_head": head, "requirement_id": rid, "confirmed": True})["head"]
        done = self.view(head)
        self.assertEqual(self.sized(done), {})
        now = next(r for r in done["requirements"] if r["id"] == row["id"])
        self.assertEqual((now["sides"], now["accepted"]), ([3.72, 5.5], [[3.8, 5.5]]))
        self.assertFalse({"proposed", "proposed_also", "proposed_reason"} & set(now))


class Workspace(_Service):
    """Through the real service: the gate, his acceptance, and the new version."""

    def test_the_page_gets_clear_sizes_and_the_short_rows(self):
        shown = self.view()
        self.assertEqual(shown["room_sizes"]["clear"]["level_0/level_0_kitchen_1"][:2], [5.55, 5.3])
        sized = [f for f in shown["review_findings"] if f.get("room_size")]
        self.assertEqual(len(sized), 6)
        self.assertTrue(all(f["room_size"] == "short" and f["accept_design_value"] for f in sized))

    def test_approval_waits_until_he_accepts_the_size(self):
        kitchen = next(r for r in rows() if r.get("family") == "kitchen")
        before = [f["requirement_id"] for f in self.view()["review_findings"] if f.get("room_size")]
        self.assertIn(kitchen["id"], before)
        out = self.S.accept_design_value(self.store, self.project, self.actor, {
            "action": "accept_design_value", "expected_head": self.head, "requirement_id": kitchen["id"],
            "confirmed": True})
        after = self.view(out["head"])
        self.assertNotIn(kitchen["id"], [f["requirement_id"] for f in after["review_findings"] if f.get("room_size")])
        row = next(r for r in after["requirements"] if r["id"] == kitchen["id"])
        self.assertEqual((row["sides"], row["source_id"]), ([5.55, 5.3], "review:owner"))
        self.assertIn("قرار المالك في المراجعة", after["brief"])
        self.assertEqual(self.S.workspace(self.store, self.project, self.actor).get(self.head).model, villa(),
                         "the geometry he accepted is the version's own")

    def test_a_new_version_at_the_stated_clear_sizes(self):
        out = self.S.clear_sizes_version(self.store, self.project, self.actor, {
            "action": "clear_sizes_version", "expected_head": self.head, "confirmed": True})
        ws = self.S.workspace(self.store, self.project, self.actor)
        self.assertEqual(ws.get(self.head).model, villa(), "the stored version keeps its geometry")
        new = ws.get(out["head"]).model
        self.assertEqual(tuple(round(v, 3) for v in RD.clear_sizes(new)[("level_0", "level_0_kitchen_1")]), (5.55, 5.5))
        shown = self.view(out["head"])
        proposed = [f for f in shown["review_findings"] if f.get("room_size") == "proposed"]
        self.assertTrue(proposed and all(f["message"].startswith("مقاس مقترح — ") for f in proposed))
        self.assertFalse(shown["authority"]["can_approve_concept"], "approval waits for his yes")
        self.assertTrue(any("مقاسات الغرف الصافية" in a for a in shown["planning_assumptions"]))
        with self.assertRaises(Exception):
            self.S.clear_sizes_version(self.store, self.project, self.actor, {
                "action": "clear_sizes_version", "expected_head": self.head, "confirmed": True})

    def test_an_older_design_import_gets_its_rows_read_from_its_brief(self):
        """V1 of the villa was imported before the brief rows existed: its requirement
        rows were copied from the design itself (designer:building)."""
        from acs_plan_store import SQLitePlanStore
        from acs_plan_store_port import SQLitePlanStoreAdapter
        db = SQLitePlanStore(Path(self.tmp.name) / "old.sqlite3")
        db.create_project(self.project, owner_id=self.actor)
        store = SQLitePlanStoreAdapter(db)
        old = [{"id": "site_width_m", "metric": "site_width_m", "expected": 30.1, "confirmed": True,
                "source": "inferred", "source_id": "designer:building", "evidence": "site_width_m: 30.1"}]
        ws = self.S.workspace(store, self.project, self.actor)
        revision = ws.propose(villa(), brief=BRIEF, requirements=old, expected_head=None, note="V1")
        store.save_revision(self.project, actor_id=self.actor, revision=revision, expected_head=None)
        shown = self.S.view(store, self.project, self.actor)
        self.assertEqual(len([f for f in shown["review_findings"] if f.get("room_size") == "short"]), 6)
        kitchen = next(f for f in shown["review_findings"] if f.get("room_size") and "المطبخ" in f["message"])
        self.assertIn("طلبتَ 5.75 × 5.5 م صافٍ", kitchen["message"])
        self.assertIn("5.55 × 5.3 م صافيًا", kitchen["message"])
        out = self.S.clear_sizes_version(store, self.project, self.actor, {
            "action": "clear_sizes_version", "expected_head": revision.id, "confirmed": True})
        kept = self.S.view(store, self.project, self.actor, out["head"])
        self.assertEqual(len([r for r in kept["requirements"] if r.get("metric") == "stated_room_size_m"]), 6)
        self.assertEqual(len([f for f in kept["review_findings"] if f.get("room_size") == "proposed"]), 6)


class SaudiWords(unittest.TestCase):
    """Research on reading the owner without guessing (2026-12-08): «المقلط» (the guests'
    dining room beside the majlis) and «السفرة» are dining rooms, and «5 في 6» is a size.
    Before, «مقلط 4×5 م» and «مقلط رجال 4 في 5» read no size, so the review never held
    the design to them."""

    def sizes(self, text):
        return [(r["family"], r["sides"], r["evidence"]) for r in BC.extract(text)
                if r["metric"] == "stated_room_size_m"]

    def test_the_dining_words_are_read(self):
        self.assertEqual(self.sizes("فيلا دورين فيها مجلس 5×6 م ومقلط 4×5 م ومطبخ 4×4 م"),
                         [("majlis", [5.0, 6.0], "مجلس 5×6"), ("dining", [4.0, 5.0], "ومقلط 4×5"),
                          ("kitchen", [4.0, 4.0], "ومطبخ 4×4")])
        self.assertEqual(self.sizes("سفرة 4×5 م"), [("dining", [4.0, 5.0], "سفرة 4×5")])
        self.assertEqual(self.sizes("مقلط الرجال ٤ × ٥ م"), [("dining", [4.0, 5.0], "مقلط الرجال ٤ × ٥")])

    def test_a_size_said_with_fi(self):
        self.assertEqual(self.sizes("مقلط رجال 4 في 5"), [("dining", [4.0, 5.0], "مقلط رجال 4 في 5")])
        self.assertEqual(self.sizes("المجلس ٥ في ٦ والسفرة ٤ م في ٤"),
                         [("majlis", [5.0, 6.0], "المجلس ٥ في ٦"), ("dining", [4.0, 4.0], "والسفرة ٤ م في ٤")])
        # «في» before a place is not a size.
        self.assertEqual(self.sizes("غرف النوم 3 في الدور الأول"), [])

    def test_a_dining_room_named_so_is_not_the_living_room(self):
        self.assertTrue(BC.in_family({"role": "", "name": "المقلط"}, "dining"))
        self.assertTrue(BC.in_family({"role": "", "name": "السفرة"}, "dining"))
        self.assertFalse(BC.in_family({"role": "", "name": "صالة السفرة"}, "living"))
        self.assertTrue(BC.in_family({"role": "", "name": "صالة السفرة"}, "dining"))
        self.assertFalse(BC.in_family({"role": "", "name": "مسفرة"}, "dining"), "a word that only holds the letters")

    def test_a_chat_edit_said_with_fi_follows_the_size(self):
        brief = "فيلا: مجلس 5 × 6 م"
        reqs = [r for r in BC.extract(brief) if r["metric"] == "stated_room_size_m"]
        model = {"floors": {"level_0": {"rooms": []}}, "levels": [{"template": "level_0"}]}
        _, now, changes = BC.follow_chat_request(model, model, brief, reqs, "كبّر المجلس الى 6 في 7")
        self.assertEqual([r["sides"] for r in now if r["metric"] == "stated_room_size_m"], [[6.0, 7.0]])
        self.assertTrue(changes)


if __name__ == "__main__":
    unittest.main(verbosity=2)
