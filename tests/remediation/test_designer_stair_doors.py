"""The owner's villa review (2026-12-17): a designer design came back with six stair
doors opening onto the flights ACS draws, and two rooms whose only window looks onto
the annex's roof terrace held as windowless.

- The free stair-door step (acs_residential_generation.land_stair_doors) slides a door
  onto the floor landing, narrows a door wider than that landing to 0.9 m, or removes a
  stair door beside the flights when the stair keeps another door on its landing; every
  change is said in Arabic and kept only when the review has nothing new.
- The designer path takes the same step when its design is saved (admit and reimport).
- A window onto a roof terrace looks outdoors.

No provider call. Synthetic fixtures; the owner's own revision stays out of the repo.
"""
from __future__ import annotations

import copy
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))

import acs_life_safety as L  # noqa: E402
from acs_residential_generation import land_stair_doors  # noqa: E402


def door(edge, offset, width=0.9, did="d"):
    return {"id": did, "edge": edge, "offset": offset, "width": width, "height": 2.1}


def window(edge, offset, width=1.6, wid="w"):
    return {"id": wid, "edge": edge, "offset": offset, "width": width, "height": 1.4, "sill": 0.9}


def room(rid, name, role, rect, doors=(), windows=(), **extra):
    return dict({"id": rid, "name": name, "role": role, "rect": list(rect), "walls": ["N", "S", "E", "W"],
                 "doors": list(doors), "windows": list(windows)}, **extra)


def block(rooms, storeys=2):
    """A villa of ``storeys`` floors, each holding ``rooms`` (copied)."""
    return {"meta": {"type": "villa"}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
            "site": {"w": 30, "d": 30},
            "levels": [{"id": "L%d" % i, "index": i, "name": ("الدور الأرضي", "الدور الأول")[i],
                        "template": "level_%d" % i} for i in range(storeys)],
            "floors": {"level_%d" % i: {"rooms": copy.deepcopy(list(rooms))} for i in range(storeys)}}


# A stated 1.35 m flight: ACS keeps it, so the floor landing takes what is left.
LANDING_N = {"floor_landing_end": "N", "flight_w": 1.35}


def villa(stair_door, bed_door, length=5.0):
    """A 3 m wide stair room (flights along z, floor landing at its north end) with
    a bedroom west of it; on the ground floor the flight rising from the floor runs
    up the west wall, beside the stair's door to the bedroom. At 5.0 m long the floor
    landing is 0.885 m deep (the owner's villa: 0.9 m)."""
    return block([
        room("stair", "الدرج الرئيسي", "stairs", [6.0, 4.0, 3.0, length], [stair_door], core_id="core",
             stair=dict(LANDING_N)),
        room("bed", "غرفة النوم", "bedroom", [0.0, 4.0, 6.0, length], [bed_door], [window("W", 2.5, 1.6, "bw")]),
        room("hall", "البهو", "lobby", [9.0, 4.0, 4.0, length], [door("N", 2.0, 1.2, "front")]),
    ])


def stair_codes(model):
    return [(i["code"], i["room_ref"][0]) for i in L.stair_review(model)[0]]


class ADoorWiderThanTheLanding(unittest.TestCase):
    """Live 2026-12-17: 1.2 m stair doors on the long wall beside a 0.9 m floor landing.
    No spot on the wall holds the whole 1.2 m leaf on the landing; at 0.9 m (about
    0.81 m clear, above DOOR_CLEAR_WIDTH_MIN_M) it fits."""

    def model(self):
        return villa(door("W", 0.9, 1.2, "sd"), door("E", 0.9, 1.2, "bd"))

    def test_the_door_is_narrowed_onto_the_landing_and_said(self):
        model = self.model()
        self.assertEqual(stair_codes(model), [("STAIR_DOOR_ON_FLIGHT", "level_0")])
        out, notes = land_stair_doors(model, [], "فيلا", disclose=True)
        self.assertEqual(stair_codes(out), [])
        rooms = {r["id"]: r for r in out["floors"]["level_0"]["rooms"]}
        sd, bd = rooms["stair"]["doors"][0], rooms["bed"]["doors"][0]
        self.assertEqual((sd["width"], bd["width"]), (0.9, 0.9), "both halves of the doorway")
        self.assertEqual(sd["offset"], bd["offset"], "one centre")
        self.assertEqual({k: r["rect"] for k, r in rooms.items()},
                         {r["id"]: r["rect"] for r in model["floors"]["level_0"]["rooms"]},
                         "no room moves or changes size")
        self.assertEqual(out["floors"]["level_1"], model["floors"]["level_1"], "the storey not held is not touched")
        self.assertEqual(len(notes), 1)
        self.assertIn("انتقل باب «الدرج الرئيسي» في الدور الأرضي", notes[0])
        self.assertIn("ضُيّق باب «الدرج الرئيسي» من 1.2 م إلى 0.9 م", notes[0])
        self.assertIn("يمكنك توسيع غرفة الدرج", notes[0])
        self.assertEqual(out["meta"]["assumptions"], notes)
        self.assertEqual(model["floors"]["level_0"]["rooms"][0]["doors"][0]["width"], 1.2,
                         "the model given is never changed")
        print("PASS: a 1.2 m stair door beside a 0.9 m landing is narrowed to 0.9 m onto it, and said")

    def test_a_door_that_fits_the_landing_keeps_its_width(self):
        model = villa(door("W", 0.9, 1.2, "sd"), door("E", 0.9, 1.2, "bd"), length=5.2)
        out, notes = land_stair_doors(model, [], "فيلا", disclose=False)
        self.assertEqual(stair_codes(out), [])
        self.assertEqual(out["floors"]["level_0"]["rooms"][0]["doors"][0]["width"], 1.2)
        self.assertEqual(len(notes), 1)
        self.assertNotIn("ضُيّق", notes[0])
        print("PASS: a door the floor landing holds is slid, not narrowed")


class ASecondDoorOnTheHalfLanding(unittest.TestCase):
    """Live 2026-12-17: a stair with its door on the floor landing and a second door,
    to a corridor, on the far end wall (the half landing). The corridor is reached
    through the hall too, so the second doorway is removed with its other half."""

    def model(self, hall_to_corridor=True):
        return block([
            room("lobby", "المدخل", "entrance", [6.0, 1.0, 7.0, 3.0],
                 [door("S", 1.5, 0.9, "ls"), door("S", 5.0, 0.9, "lh"), door("N", 3.5, 1.2, "front")]),
            room("stair", "الدرج الرئيسي", "stairs", [6.0, 4.0, 3.0, 5.0],
                 [door("N", 1.5, 0.9, "sn"), door("S", 1.5, 0.9, "ss")], core_id="core", stair=dict(LANDING_N)),
            room("hall", "البهو", "lobby", [9.0, 4.0, 4.0, 5.0],
                 [door("N", 2.0, 0.9, "hn")] + ([door("S", 2.0, 0.9, "hs")] if hall_to_corridor else [])),
            room("corr", "ممر الترفيه", "corridor", [6.0, 9.0, 7.0, 1.6],
                 [door("N", 1.5, 0.9, "cn")] + ([door("N", 5.0, 0.9, "ch")] if hall_to_corridor else [])),
        ])

    def test_the_far_wall_door_goes_and_the_landing_door_stays(self):
        model = self.model()
        self.assertEqual(stair_codes(model), [("STAIR_DOOR_ON_FLIGHT", "level_0"), ("STAIR_DOOR_ON_FLIGHT", "level_1")])
        out, notes = land_stair_doors(model, [], "فيلا", disclose=False)
        self.assertEqual(stair_codes(out), [], notes)
        for template in ("level_0", "level_1"):
            rooms = {r["id"]: r for r in out["floors"][template]["rooms"]}
            self.assertEqual([d["id"] for d in rooms["stair"]["doors"]], ["sn"], "the landing door stays")
            self.assertEqual([d["id"] for d in rooms["corr"]["doors"]], ["ch"], "the corridor's half goes with it")
        self.assertEqual(len(notes), 2)
        for note, floor in zip(notes, ("الدور الأرضي", "الدور الأول")):
            self.assertIn("أُزيل باب «الدرج الرئيسي» في " + floor, note)
            self.assertIn("ومعه باب «ممر الترفيه» المقابل", note)
            self.assertIn("بقيت كل الغرف موصولة", note)
        print("PASS: the stair door on the half landing is removed with its other half; the landing door stays")

    def test_a_new_generation_takes_the_same_step_and_says_it_once(self):
        import acs_residential_generation as G
        model = self.model()
        self.assertEqual(G._stair_landing_doors(model, None, None), 2)
        self.assertEqual(stair_codes(model), [])
        self.assertEqual(len(model["meta"]["assumptions"]), 1, model["meta"]["assumptions"])
        self.assertIn("أُزيل باب «الدرج الرئيسي»", model["meta"]["assumptions"][0])
        lonely = self.model(hall_to_corridor=False)
        self.assertEqual(G._stair_landing_doors(lonely, None, None), 0, "the only way in is kept here too")
        print("PASS: a new generation removes the same door for free and says it once")

    def test_a_door_that_is_the_only_way_in_stays(self):
        model = self.model(hall_to_corridor=False)
        out, notes = land_stair_doors(model, [], "فيلا", disclose=False)
        for template in ("level_0", "level_1"):
            ids = [d["id"] for d in out["floors"][template]["rooms"][1]["doors"]]
            self.assertEqual(ids, ["sn", "ss"], "the corridor has no other way in: its doorway is kept")
        self.assertTrue(all("أُزيل" not in n for n in notes), notes)
        print("PASS: a stair door that is a room's only way in is never removed")


class TheDesignerPathTakesTheStep(unittest.TestCase):
    def test_admit_and_reimport_run_the_step_before_saving(self):
        src = (ROOT / "acs_designer_workspace.py").read_text(encoding="utf-8")
        for start in ("def admit(", "def _imported("):
            body = src[src.index(start):]
            body = body[:body.index("\ndef ")]
            self.assertLess(body.index("building = _stair_doors(building, admitted, ws)"),
                            body.index("SERVICE._admit_generated("), start)
        print("PASS: admit and reimport take the free stair-door step before the design is saved")

    def test_the_step_fixes_a_design_and_keeps_a_locked_room(self):
        import acs_designer_workspace as DW

        class Rev:
            def __init__(self, locked):
                self.locked_rooms = locked

        class WS:
            def __init__(self, locked=()):
                self.head = "h1"
                self._rev = Rev(locked)

            def get(self, _id):
                return self._rev

        design = villa(door("W", 0.9, 1.2, "sd"), door("E", 0.9, 1.2, "bd"))
        admitted = {"brief": "فيلا", "requirements": []}
        fixed = DW._stair_doors(copy.deepcopy(design), admitted, WS())
        self.assertEqual(stair_codes(fixed), [])
        self.assertTrue(any("ضُيّق" in n for n in fixed["meta"]["assumptions"]), "said in the design's assumptions")
        kept = DW._stair_doors(copy.deepcopy(design), admitted, WS(locked=[["level_0", "stair"]]))
        self.assertEqual(kept, design, "a locked stair room is never changed")
        print("PASS: the designer's step fixes the doors, says so, and leaves a locked room as it is")

    def test_the_designer_is_told_where_stair_doors_go(self):
        import acs_agent_designer as D
        flat = " ".join(D.SYSTEM.split())
        self.assertIn('"stair": {"floor_landing_end": "N"}', flat)
        self.assertIn("never on the far end wall (the half landing)", flat)
        self.assertNotIn("stair_review", D.SYSTEM + D.RUBRIC, "its sandbox has no stair review to run")
        print("PASS: the designer's instructions say where a stair room's doors go")


class AWindowOntoTheRoofTerrace(unittest.TestCase):
    def model(self, role):
        rooms = [room("guest", "غرفة الضيف", "bedroom", [0.0, 0.0, 4.0, 4.0], [door("N", 2.0, 0.9, "gd")],
                      [window("S", 2.0, 1.6, "gw")]),
                 room("corr", "الممر", "corridor", [0.0, -1.5, 8.0, 1.5], [door("S", 2.0, 0.9, "cd")]),
                 room("rt", "سطح الجلسة", role, [0.0, 4.0, 4.0, 3.0], [], [], walls=["N"])]
        return {"meta": {"type": "villa"}, "wall_t": 0.2, "wall_h": 3.0, "floor_height": 3.2,
                "site": {"w": 20, "d": 20},
                "levels": [{"id": "L0", "index": 0, "name": "الملحق العلوي", "template": "level_0"}],
                "floors": {"level_0": {"rooms": rooms}}}

    def test_it_looks_outdoors(self):
        from acs_residential_access import room_quality
        for role in ("roof_terrace", "roof_garden", "terrace"):
            blocking, advisory = room_quality(self.model(role))
            self.assertNotIn("ROOM_NO_EXTERIOR_WINDOW", [i["code"] for i in blocking + advisory], role)
        blocking, _ = room_quality(self.model("living"))
        self.assertIn("ROOM_NO_EXTERIOR_WINDOW", [i["code"] for i in blocking],
                      "a window onto an indoor room still does not count")
        print("PASS: a bedroom window onto the roof terrace looks outdoors; onto an indoor room it does not")


if __name__ == "__main__":
    unittest.main()
