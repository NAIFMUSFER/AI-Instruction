"""B13 (2026-12-10): the plan review holds every room to the Saudi housing minimum
sizes, «اشتراطات المباني السكنية، البند 4-1-5» (MoMAH 2024, «اشتراطات إنشاء المباني
السكنية»), read from acs_room_minimums.json: a minimum clear area and a minimum
clear width per use. Before, the review held a room to a clear width alone
(MIN_SHORT_SIDE_M: 2.1 m for a habitable room).

* a habitable room below either minimum waits for the owner, as a narrow room did
  (ROOM_TOO_NARROW, «أقبل غرفة ضيقة»); a kitchen, bathroom, WC or corridor below
  its minimum is a note, in a villa as in an apartment building;
* every line names the minimum and its source, in plain Arabic;
* a room drawn as a bathroom but named a WC («دورة مياه الضيوف») is held to the WC's
  row, «حمام» to the bathroom's;
* a version the owner approved before keeps the rules it was approved under: what
  only the new minimums find there is a note, so it never turns failing;
* the generators plan rooms that meet the minimums (the overlap trim, the floor
  fallback, the two-flat fallbacks), and keep a size the owner stated.
"""
import copy
import json
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(HERE))

import acs_agent_designer as D  # noqa: E402
import acs_floor_layout as L  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as G  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from test_review_gates import ACTOR, PROJECT, Store, pilot, villa_two_bedrooms  # noqa: E402

CITATION = "اشتراطات المباني السكنية، البند 4-1-5"
# The verified values of clause 4-1-5 (area m², width m), checked against the
# official text on 2026-12-10.
SAUDI = {"majlis": (11.2, 2.8), "dining": (11.2, 2.8), "living": (11.2, 2.8), "bedroom": (6.5, 2.1),
         "kitchen": (5, 1.8), "bathroom": (2.8, 1.4), "wc": (1.5, 1.0), "maid_room": (6.5, 2.1),
         "driver_room": (6.5, 2.1), "guard_room": (6.5, 2.1), "corridor": (None, 0.9)}


def with_room(role, name, rect, windows=({"edge": "E", "offset": 1.0, "width": 1.0},)):
    model = villa_two_bedrooms()
    model["floors"]["g"]["rooms"].append({"id": "new", "role": role, "name": name, "rect": list(rect),
                                          "walls": ["N", "S", "E", "W"], "doors": [],
                                          "windows": [dict(w, sill=0.9, height=1.4) for w in windows]})
    return model


def size_findings(items):
    return [i for i in items if i["code"] == "ROOM_TOO_NARROW" and i["room_ref"] == ["g", "new"]]


class Table(unittest.TestCase):
    def test_the_rows_are_the_clause_values(self):
        table = json.loads((ROOT / "acs_room_minimums.json").read_text(encoding="utf-8"))
        self.assertEqual(table["citation_ar"], CITATION)
        rows = {row["key"]: row for row in table["rooms"]}
        for key, (area, width) in SAUDI.items():
            self.assertEqual((rows[key]["min_area_m2"], rows[key]["min_width_m"], rows[key]["source"]),
                             (area, width, "momah_2024"), key)
        # ACS's own floors kept from before are no regulation and say so.
        self.assertEqual({k for k, r in rows.items() if r["source"] != "momah_2024"}, {"office", "entrance", "lobby"})
        self.assertEqual(A.min_width({"role": "bedroom"}), 2.1)
        self.assertEqual(A.min_area({"role": "majlis"}), 11.2)
        self.assertIsNone(A.minimum_of({"role": "terrace"}))

    def test_a_bathroom_named_a_wc_is_held_to_the_wc_row(self):
        for name, key in (("دورة مياه الضيوف", "wc"), ("مغاسل ودورة مياه الضيوف", "wc"), ("مرحاض", "wc"),
                          ("دورة المياه", "wc"), ("Guest WC", "wc"), ("حمام", "bathroom"),
                          ("حمام الضيوف", "bathroom"), ("حمام ودورة مياه", "bathroom"), ("", "bathroom")):
            self.assertEqual(A.minimum_of({"role": "bathroom", "name": name})["key"], key, name)
        self.assertEqual(A.minimum_of({"role": "wc", "name": "حمام"})["key"], "wc", "a WC role stays a WC")

    def test_the_designer_sandbox_mounts_the_table(self):
        self.assertIn("acs_room_minimums.json", D.CHECK_DATA)
        self.assertIn("acs_room_minimums.json", [name for name, _ in D.check_bundle()])

    def test_no_default_room_size_is_below_its_minimum(self):
        """The sizes ACS assumes for a room the owner names without one («افتراض — عدّله»)."""
        words = json.loads((ROOT / "acs_room_words.json").read_text(encoding="utf-8"))
        for row in words["rooms"]:
            if "default_m" not in row:
                continue
            w, d = row["default_m"]
            for role in row["roles"]:
                held = A.minimum_of({"role": role})
                if held:
                    self.assertGreaterEqual(min(w, d), held["min_width_m"], role)
                    self.assertGreaterEqual(w * d, held.get("min_area_m2") or 0, role)

    def test_the_usual_sizes_the_designer_is_told_are_not_below_their_minimum(self):
        """The villa sizes it starts from when the brief gives none (printed most often in Saudi
        housing developments' own plans, 2026-12): a habit of the market, never under the clause."""
        said = " ".join((ROOT / "acs_agent_designer.py").read_text(encoding="utf-8").split())
        said = said[said.index("majlis 4.0 x 5.3 m"):said.index("A larger plot gives its extra area")]
        rooms = {"majlis": "majlis", "dining": "dining", "living": "living", "kitchen": "kitchen", "main bedroom": "bedroom",
                 "bedroom": "bedroom", "bathroom": "bathroom", "guest WC": "wc", "maid": "maid_room"}
        read = {name.strip(): (float(w), float(d)) for name, w, d in re.findall(r"([A-Za-z ]+?) (\d\.\d+) x (\d\.\d+)", said)}
        for name, role in rooms.items():
            w, d = read[name]
            held = A.minimum_of({"role": role})
            self.assertGreaterEqual(min(w, d), held["min_width_m"], name)
            self.assertGreaterEqual(w * d, held["min_area_m2"], name)
        # The quick generator starts from the same sizes, so the two ways to a villa agree.
        # The layout call of a house reads it; the openings call draws doors and windows only.
        self.assertNotIn("4.0 x 5.3", G.OPENINGS_SYSTEM)
        quick = " ".join(G.SINGLE_DWELLING_PLANNING.split())
        quick = quick[quick.index("majlis 4.0 x 5.3 m"):quick.index("Spare area goes to")]
        again = re.findall(r"([A-Za-z ]+?) (\d\.\d+) x (\d\.\d+)", quick)
        self.assertEqual({name.strip() for name, _, _ in again}, set(rooms))
        for name, w, d in again:
            self.assertEqual((float(w), float(d)), read[name.strip()], name)


    def test_both_ways_to_a_full_design_read_how_a_villas_kitchen_yard_and_basement_are_laid_out(self):
        """The same villa designed twice on 24 Dec 2026: two reviewers who did not know which was
        which preferred the one with these, and named them. Said as additions, never silently."""
        import acs_agent_designer as D
        import acs_openai_design as OD
        body = json.dumps(OD.request("فيلا دورين على أرض 20 × 30 م"), ensure_ascii=False).replace("\\n", " ")
        for told in (D.system_prompt(True), body):
            told = " ".join(told.split())
            for line in ("the kitchen has its own outside door", "the مقلط has a window",
                         "Draw the open yard", "Say in meta.assumptions which of these you added",
                         "a basement is as large as its rooms"):
                self.assertIn(line, told)


class Review(unittest.TestCase):
    def test_floor_walls_are_measured_once_per_template_in_one_read_only_pass(self):
        import acs_room_dimensions as RD

        model = with_room("kitchen", "المطبخ", [8, 0, 2.0, 2.6], windows=())
        ground = model["floors"]["g"]
        ground["rooms"].append(dict(ground["rooms"][-1], id="second", rect=[8, 3, 1.7, 3]))
        first = model["floors"]["f"] = copy.deepcopy(ground)
        model["levels"].extend([{"id": "L1", "index": 1, "template": "f"},
                                {"id": "L2", "index": 2, "template": "f"}])
        # Same room keys, different walls. The next pass must see the changes too.
        for walls in ("none", ["N", "S", "E", "W"]):
            for room in first["rooms"]:
                room["walls"] = walls
            for read in (A.room_quality, A.narrow_rooms):
                before = copy.deepcopy(model)
                measure = RD.clear_room_size
                with patch.object(RD, "clear_room_size", side_effect=lambda room, building, **kw: measure(room, building)):
                    expected = read(model)
                with patch.object(RD, "floor_walls", wraps=RD.floor_walls) as wall_calls:
                    self.assertEqual(read(model), expected)
                    self.assertCountEqual([call.args[1] for call in wall_calls.call_args_list], ["g", "f"])
                self.assertEqual(model, before)

    def test_a_majlis_below_its_area_waits_for_the_owner(self):
        model = with_room("majlis", "المجلس", [8, 6, 3.2, 3.6])      # 3.0 x 3.4 = 10.2 m² clear
        blocking, _ = A.room_quality(model)
        found = size_findings(blocking)
        self.assertEqual(len(found), 1, blocking)
        self.assertEqual((found[0]["severity"], found[0]["accept"]), ("error", "أقبل غرفة ضيقة"))
        self.assertIn("«المجلس» مساحته الصافية 10.2 م²، أقل من الحد الأدنى للمجلس (مساحة 11.2 م²) في "
                      + CITATION + "؛ وسّعه.", found[0]["message"])
        self.assertNotIn("أقصر أضلاعه", found[0]["message"], "3.0 m wide meets the 2.8 m width")
        # The owner's acceptance makes it a note, as for a narrow room.
        _, notes = A.room_quality(model, {("ROOM_TOO_NARROW", "g", "new")})
        self.assertEqual(len(size_findings(notes)), 1)
        # 3.4 x 3.6 on the centrelines is 3.2 x 3.4 = 10.88 m²: still short; 3.6 x 3.6 is 11.56.
        self.assertTrue(size_findings(A.room_quality(with_room("majlis", "المجلس", [8, 6, 3.4, 3.6]))[0]))
        self.assertFalse(size_findings(A.room_quality(with_room("majlis", "المجلس", [8, 6, 3.6, 3.6]))[0]))

    def test_width_and_area_are_both_named(self):
        model = with_room("bedroom", "غرفة نوم 3", [8, 6, 2.2, 3.2])  # 2.0 x 3.0 = 6 m² clear
        found = size_findings(A.room_quality(model)[0])
        self.assertIn("أقصر أضلاعه الصافية 2 م ومساحته الصافية 6 م²، أقل من الحد الأدنى لغرفة النوم "
                      "(عرض 2.1 م ومساحة 6.5 م²) في " + CITATION, found[0]["message"])

    def test_a_service_room_below_its_minimum_is_a_note_in_a_villa_too(self):
        for role, name, rect, said in (
                ("kitchen", "المطبخ", [8, 0, 2.0, 2.6], "مساحته الصافية 4.32 م²، أقل من الحد الأدنى للمطبخ (مساحة 5 م²)"),
                ("bathroom", "حمام", [8, 0, 1.5, 3.0], "أقصر أضلاعه الصافية 1.3 م، أقل من الحد الأدنى للحمام (عرض 1.4 م)"),
                ("bathroom", "دورة مياه الضيوف", [8, 0, 1.4, 1.4],
                 "مساحته الصافية 1.44 م²، أقل من الحد الأدنى لدورة المياه (مساحة 1.5 م²)")):
            with self.subTest(name=name):
                model = with_room(role, name, rect, windows=())
                self.assertFalse(size_findings(A.room_quality(model)[0]), "never blocking")
                evidence = existing_geometry_verifier(model)
                notes = [n for n in evidence["advisories"] if n["code"] == "ROOM_TOO_NARROW" and "[g/new]" in n["message"]]
                self.assertEqual(len(notes), 1, evidence["advisories"])
                self.assertIn(said + " في " + CITATION, notes[0]["message"])
                self.assertNotIn("ROOM_TOO_NARROW", {i["code"] for i in evidence["issues"]})
        # A WC this size is no bathroom: 1.2 x 1.3 clear meets the WC's 1.0 m and 1.5 m².
        model = with_room("bathroom", "دورة مياه الضيوف", [8, 0, 1.4, 1.5], windows=())
        self.assertFalse([n for n in existing_geometry_verifier(model)["advisories"]
                          if n["code"] == "ROOM_TOO_NARROW" and "[g/new]" in n["message"]])

    def test_the_designer_sandbox_reads_the_same_minimum(self):
        model = with_room("majlis", "المجلس", [8, 6, 3.2, 3.6])
        with tempfile.TemporaryDirectory() as tmp:
            for name, data in D.check_bundle():
                (Path(tmp) / name).write_bytes(data)
            (Path(tmp) / "building.json").write_text(json.dumps(model), encoding="utf-8")
            code = ("import json, acs_residential_access as A; b = json.load(open('building.json'));"
                    "print(json.dumps([i['message'] for i in A.room_quality(b)[0] if i['code'] == 'ROOM_TOO_NARROW']))")
            run = subprocess.run([sys.executable, "-I", "-c", "import sys; sys.path.insert(0, %r); " % tmp + code],
                                 capture_output=True, text=True, cwd=tmp)
        self.assertEqual(run.returncode, 0, run.stderr[-800:])
        self.assertEqual(len(json.loads(run.stdout)), 1, run.stdout)
        self.assertIn("مساحته الصافية 10.2 م²، أقل من الحد الأدنى للمجلس", json.loads(run.stdout)[0])


def before_b13(room):
    """The rules before acs_room_minimums.json: a clear width by role, no area."""
    width = A.BEFORE_WIDTH_M.get(str(room.get("role") or "").lower())
    return None if width is None else {"min_width_m": width, "min_area_m2": None, "source": "acs"}


class ApprovedVersions(unittest.TestCase):
    """A design the owner approved before the minimums applied never turns failing
    when he opens it again; a new version of it is held to them."""

    def setUp(self):
        S._review_cache.clear()
        self.addCleanup(S._review_cache.clear)
        building = pilot()
        room = next(r for r in building["floors"]["level_1"]["rooms"] if r["id"] == "level_1_dress_2")
        room.update(role="dining", name="غرفة طعام")       # 2.6 x 2.8 m clear: 2.1 m wide was enough
        self.building = building

    def test_an_approved_version_keeps_the_rules_it_was_approved_under(self):
        held = Store()
        self.addCleanup(held.temp.cleanup)
        with patch.object(A, "minimum_of", before_b13):
            rid = held.admit(copy.deepcopy(self.building))
            self.assertTrue(S.view(held.store, PROJECT, ACTOR)["authority"]["can_approve_concept"])
            held.approve(rid)
        S._review_cache.clear()
        view = S.view(held.store, PROJECT, ACTOR)
        self.assertEqual(S.workspace(held.store, PROJECT, ACTOR).history()[-1]["state"], "APPROVED")
        self.assertTrue(view["authority"]["can_approve_concept"], view["review_findings"])
        found = [f for f in view["review_findings"] if f["code"] == "ROOM_TOO_NARROW"]
        self.assertEqual(len(found), 1, found)
        self.assertEqual(found[0]["severity"], "advisory")
        self.assertIn("أقل من الحد الأدنى لغرفة الطعام (عرض 2.8 م ومساحة 11.2 م²) في " + CITATION
                      + "؛ اعتُمدت هذه النسخة قبل العمل بهذا الحد، فيُطبَّق على نسخها الجديدة.", found[0]["message"])
        self.assertNotIn("accept_room", found[0])

    def test_a_new_version_is_held_to_the_minimums(self):
        held = Store()
        self.addCleanup(held.temp.cleanup)
        held.admit(copy.deepcopy(self.building))
        view = S.view(held.store, PROJECT, ACTOR)
        self.assertFalse(view["authority"]["can_approve_concept"])
        found = [f for f in view["review_findings"] if f["code"] == "ROOM_TOO_NARROW"]
        self.assertEqual([(f["room_ref"], f["accept_room"]) for f in found],
                         [(["level_1", "level_1_dress_2"], "أقبل غرفة ضيقة")])

    def test_a_room_the_old_rules_held_too_stays_as_the_owner_left_it(self):
        model = with_room("maid_room", "غرفة خادمة", [8, 6, 3.65, 1.95])   # 1.75 m clear: below 2.1 before
        self.assertTrue(A.held_before(model, model["floors"]["g"]["rooms"][-1]))
        with A.approved_context(True):
            blocking, _ = A.room_quality(model)
        self.assertEqual(len(size_findings(blocking)), 1, "it was found before: an approval accepted it")
        with A.approved_context(True):
            blocking, _ = A.room_quality(with_room("majlis", "المجلس", [8, 6, 3.2, 3.6]))
        self.assertFalse(size_findings(blocking), "found by the new minimums only: a note")


class Generators(unittest.TestCase):
    def test_the_overlap_trim_keeps_the_minimum_area(self):
        def pair(depth):
            return {"wall_t": 0.2, "floors": {"level_0": {"rooms": [
                {"id": "a", "role": "majlis", "rect": [0, 0, 3.6, depth]},
                {"id": "b", "role": "majlis", "rect": [3.3, 0, 3.6, depth]}]}},
                "levels": [{"index": 0, "template": "level_0"}]}
        # 3.3 m left is 3.1 m clear, wide enough; 3.1 x 3.4 = 10.54 m² is not.
        self.assertIsNone(G._trim_overlaps(pair(3.6), [("level_0", "a", "b")]))
        trimmed = G._trim_overlaps(pair(4.0), [("level_0", "a", "b")])
        self.assertIsNotNone(trimmed, "3.1 x 3.8 = 11.78 m²")
        for room in trimmed["floors"]["level_0"]["rooms"]:
            self.assertIsNone(A.below_minimum(trimmed, room), room)

    @staticmethod
    def row(role, name="", target=None):
        return {"role": role, "name": name, "target": target, "basis": "clear", "approx": False, "deps": []}

    @staticmethod
    def clear(width, depth):
        return width - L.F.WALL_T, depth - L.F.WALL_T

    def test_the_floor_fallback_plans_unsized_rooms_at_their_minimums(self):
        for role, name, width in (("dining", "غرفة الطعام", 3.2), ("bathroom", "حمام", 1.6),
                                  ("kitchen", "المطبخ", 2.7), ("bedroom", "غرفة نوم", 2.7)):
            depth, _ = L._row_depth(self.row(role, name), width)
            w, d = self.clear(width, depth)
            area, side = SAUDI[role]
            self.assertGreaterEqual(min(w, d), side - 1e-9, role)
            self.assertGreaterEqual(w * d, area - 1e-9, role)
        with self.assertRaises(L._NotFitted):
            L._row_depth(self.row("majlis", "المجلس"), 2.9)            # 2.7 m clear: below 2.8
        # A floor that cannot hold its rooms at their minimums is laid out as before
        # (_best_width retries on the planning floors alone); the review holds the rest.
        token = L._MINIMUMS_HELD.set(False)
        try:
            self.assertAlmostEqual(L._row_depth(self.row("majlis", "المجلس"), 2.9)[0], L.DEFAULT_M2["majlis"] / 2.9)
        finally:
            L._MINIMUMS_HELD.reset(token)
        # An en-suite bathroom and a dining room opening off the living room.
        for dep, area, side in ((self.row("bathroom", "حمام"), 2.8, 1.4), (self.row("dining", "السفرة"), 11.2, 2.8),
                                (self.row("bathroom", "دورة مياه الضيوف"), 1.5, 1.0)):
            w, d = self.clear(L._dep_width(dep), L._dep_depth(dep))
            self.assertGreaterEqual(min(w, d), side - 1e-9, dep["name"])
            self.assertGreaterEqual(w * d, area - 1e-9, dep["name"])

    def test_a_size_the_owner_stated_is_kept(self):
        stated = self.row("bedroom", "غرفة نوم", target=(2.5, 2.55))  # 6.375 m² clear, below 6.5: his size
        depth, _ = L._row_depth(stated, 2.7)
        self.assertAlmostEqual((2.7 - L.F.WALL_T) * (depth - L.F.WALL_T), 6.375, places=6)
        least, _ = L._row_depth(stated, 2.7, stated=False)
        self.assertGreaterEqual((2.7 - L.F.WALL_T) * (least - L.F.WALL_T), 6.5 - 1e-9,
                                "shrunk to fit, a stated room keeps the minimum")

    def test_the_two_flat_fallbacks_check_the_room_they_draw(self):
        living = {"role": "living", "name": "صالة"}
        self.assertFalse(A.fits_minimum(living, 2.9, 5.0), "2.7 m clear")
        self.assertFalse(A.fits_minimum(living, 3.2, 3.8), "3.0 x 3.6 = 10.8 m²")
        self.assertTrue(A.fits_minimum(living, 3.2, 4.0))
        self.assertTrue(A.fits_minimum({"role": "bathroom", "name": "دورة مياه"}, 1.4, 1.9), "a WC: 1.2 x 1.7")
        self.assertFalse(A.fits_minimum({"role": "bathroom", "name": "حمام"}, 1.4, 1.9))
        # A column shared by weight: a majlis 3.33 m deep across 3.77 m is 11.17 m² clear;
        # it takes the 1 cm it lacks from the bedrooms, which can spare it.
        rows = [{"role": "majlis", "name": "مجلس"}, {"role": "living", "name": "صالة"},
                {"role": "bedroom", "name": "غرفة نوم"}, {"role": "bedroom", "name": "غرفة نوم"}]
        weights, floors = [1.1, 1.3, 1, 1], [2.7] * 4
        ends = A.row_ends(rows, weights, 3.77, 4.0, 16.4, floors, digits=2)
        depths = [b - a for a, b in zip([4.0] + ends[:-1], ends)]
        self.assertTrue(all(A.fits_minimum(r, 3.77, d) for r, d in zip(rows, depths)), depths)
        self.assertEqual(ends[-1], 16.4)
        plain = A.row_ends(rows[2:], [1, 1], 3.77, 4.0, 10.0, [2.7] * 2, digits=2)
        self.assertEqual(plain, [7.0, 10.0], "rows that meet their minimums keep their shares")
        # A column too short for every row's minimum keeps the shares by weight: the plan is
        # drawn and the review holds the short rooms for the owner, as for any plan.
        self.assertEqual(A.row_ends(rows, weights, 3.77, 4.0, 16.0, floors, digits=2), [7.0, 10.55, 13.28, 16.0])


if __name__ == "__main__":
    unittest.main()
