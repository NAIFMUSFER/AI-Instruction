"""An openings reply is read room by room, and only what no rule can supply is asked again.

Live, 2026-12-08 (the owner's laptop, quick generation, job b0ee235d): a two-storey villa
on a 20 x 30 m plot. The outline, both plan chunks, the repair and the ground storey's
openings were paid and drawn. The upper storey's openings reply, 13 rooms, ended normally
(not cut off) and was refused whole for what it lacked, so the job stopped at
«لم يكتمل تفصيل الفتحات» after 6 of its 8 requests, with 2 unspent.

Now:
- what a rule supplies is supplied for free: a list the reply left out is empty, a key the
  stage does not read is left alone, a door without a material is wood, a window without a
  sill sits at 0.9 m (1.6 m in a bathroom), a light point without a position is not drawn,
  a room nobody asked for is ignored;
- the rooms a reply left without openings that can be placed are asked for once more,
  alone and with the rest of the storey drawn, while the request budget has one;
- a first reply with no room in it to read (not JSON, no list) is asked once more too;
- a corrective reply is drawn whole or not at all, as before, and one that is not JSON no
  longer fails a plan whose openings are all drawn.
"""
import copy
import json
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(ROOT / "tests" / "remediation"))
import acs_provider_budget as B  # noqa: E402
import acs_residential_access as A  # noqa: E402
import acs_residential_generation as R  # noqa: E402
import acs_understand as U  # noqa: E402
import acs_workspace_http as H  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402
from test_entrance_door import DONE, GROUND, as_drawn, entry, live, walled_in  # noqa: E402

BRIEF = "عمارة ثلاثة أدوار في كل دور شقتان"
KEY = {r["id"]: r for f in live()["floors"].values() for r in f["rooms"]}


def stripped():
    """The fixture's plan before its openings stage: every room without openings."""
    model = live()
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            room["doors"], room["windows"], room["points"] = [], [], []
    return model


def rows(ids):
    """The fixture's own openings for ``ids``: what a complete reply holds."""
    return [{"id": i, "doors": copy.deepcopy(KEY[i]["doors"]), "windows": copy.deepcopy(KEY[i]["windows"]),
             "points": []} for i in ids]


def provider(asked, edit=lambda found, n: found, consume=False):
    """Answers request ``n`` with ``edit(rows, n)``: rows as JSON, or a string sent as it is."""
    def call(text, **kw):
        if consume:
            B.consume()
        context = json.loads(text)
        asked.append(context)
        reply = edit(rows(context["requested_ids"]), len(asked))
        return reply if isinstance(reply, str) else json.dumps({"rooms": reply}, ensure_ascii=False)
    return call


def run(edit=lambda found, n: found, budget=None):
    asked = []
    with patch.object(U, "call_llm", side_effect=provider(asked, edit)):
        result = R.detail(stripped(), BRIEF, budget or {"used": 0, "limit": 8}, requirements=[])
    return result, asked


def openings(model):
    return {r["id"]: (r["doors"], r["windows"]) for f in model["floors"].values() for r in f["rooms"]}


class ReadRoomByRoom(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.whole, asked = run()
        assert len(asked) == 2, "one request a storey when every reply is complete"
        assert entry(A.detail_issues(cls.whole)) == []   # FB-14: entry() keeps the D1-31 bedrooms out

    def test_a_room_the_reply_left_out_is_asked_for_alone_once(self):
        result, asked = run(lambda found, n: found[:-1] if n == 1 else found)
        self.assertEqual(len(asked), 3, "both storeys, and once more for the room left out")
        first, again = asked[0], asked[1]
        self.assertEqual(again["target_template"], first["target_template"])
        self.assertEqual(again["requested_ids"], first["requested_ids"][-1:])
        drawn = {r["id"]: r for r in again["all_rooms"]}
        self.assertTrue(all(drawn[i]["doors"] == KEY[i]["doors"] for i in first["requested_ids"][:-1]),
                        "the rooms already drawn are in view, so the doorway can meet its other half")
        self.assertEqual(openings(result), openings(self.whole), "the same plan as a complete reply gives")
        self.assertEqual(entry(A.detail_issues(result)), [])   # FB-14: not the D1-31 bedrooms
        print("PASS: a room an openings reply left out is asked for alone, once, and the plan is finished")

    def test_what_a_rule_supplies_costs_no_request(self):
        bathrooms = {i for i, r in KEY.items() if r.get("role") == "bathroom" and r["windows"]}
        self.assertTrue(bathrooms, "the fixture has a bathroom window")

        def sparse(found, n):
            for row in found:
                for door in row["doors"]:
                    door.pop("material", None)
                for window in row["windows"]:
                    window.pop("sill", None)
                if not row["windows"]:
                    del row["windows"]
                row["points"] = [{"id": "p", "type": "light"}]
                row["name"] = "اسم لا يقرؤه هذا الطور"
            return found + [{"id": "not_asked", "doors": [{"edge": "Q"}]}]
        result, asked = run(sparse)
        self.assertEqual(len(asked), 2, "no request for what a rule supplies")
        rooms = {r["id"]: r for f in result["floors"].values() for r in f["rooms"]}
        self.assertTrue(all(d["material"] for r in rooms.values() for d in r["doors"]))
        self.assertEqual({d["material"] for r in rooms.values() for d in r["doors"]
                          if d.get("id") in {x.get("id") for x in KEY[r["id"]]["doors"]}}, {"wood"})
        for rid, room in rooms.items():
            for window in room["windows"]:
                self.assertEqual(window["sill"], 1.6 if rid in bathrooms else 0.9, rid)
            self.assertEqual(room["points"], [], "a light point with no position is not drawn")
            self.assertNotEqual(room.get("name"), "اسم لا يقرؤه هذا الطور")
        self.assertNotIn("not_asked", rooms)
        self.assertEqual(entry(A.detail_issues(result)), [])   # FB-14: not the D1-31 bedrooms
        print("PASS: missing lists, materials, sills and light positions are supplied without a request")

    def test_a_room_with_an_opening_no_rule_can_place_is_asked_again(self):
        def no_wall(found, n):
            if n == 1:
                found[0]["doors"] = [dict(found[0]["doors"][0], edge="top")]
            return found
        result, asked = run(no_wall)
        self.assertEqual(len(asked), 3)
        self.assertEqual(asked[1]["requested_ids"], asked[0]["requested_ids"][:1])
        self.assertEqual(openings(result), openings(self.whole))
        print("PASS: a door with no wall is not guessed: its room is asked for again")

    def test_a_first_reply_with_no_room_to_read_is_asked_once_more(self):
        for unread in ("سأرسل الفتحات لاحقًا.", '{"rooms": "none"}', "{}", '{"rooms": []}'):
            result, asked = run(lambda found, n, unread=unread: unread if n == 1 else found)
            self.assertEqual(len(asked), 3, unread)
            self.assertEqual(asked[1]["requested_ids"], asked[0]["requested_ids"], unread)
            self.assertEqual(openings(result), openings(self.whole), unread)
        print("PASS: a first openings reply with nothing to read is asked once more, not a failed job")

    def test_a_second_reply_that_still_leaves_a_room_out_fails_the_stage_resumably(self):
        with self.assertRaises(PlanError) as failed:
            run(lambda found, n: found[:-1] if n <= 2 else found)
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertIn(failed.exception.code, H.RESUMABLE_ERRORS)
        asked = []
        with patch.object(U, "call_llm", side_effect=provider(asked, lambda found, n: found[:-1] if n <= 2 else found)):
            with self.assertRaises(PlanError):
                R.detail(stripped(), BRIEF, {"used": 0, "limit": 8}, requirements=[])
        self.assertEqual(len(asked), 2, "one more request, not a loop")
        print("PASS: the room is asked for once more only; then the stage stops and can be resumed")

    def test_no_request_is_asked_beyond_the_customers_limit(self):
        events, asked = [], []
        leave = lambda found, n: found[:-1] if n == 2 else found  # noqa: E731
        with B.limited(2) as budget, patch.object(R, "emit", side_effect=lambda *a, **k: events.append((a, k))):
            with patch.object(U, "call_llm", side_effect=provider(asked, leave, consume=True)):
                with self.assertRaises(PlanError) as failed:
                    R.detail(stripped(), BRIEF, budget, requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertEqual(len(asked), 2)
        self.assertEqual(budget["used"], 2)
        saved = [k["checkpoint"]["done"] if "checkpoint" in k else a[1]["done"] for a, k in events]
        self.assertEqual(saved[-1], [asked[0]["target_template"] + ":0"],
                         "the storey drawn whole is saved; the other is asked again on a resume")
        asked = []
        with B.limited(3) as budget, patch.object(U, "call_llm", side_effect=provider(asked, leave, consume=True)):
            result = R.detail(stripped(), BRIEF, budget, requirements=[])
        self.assertEqual((len(asked), budget["used"]), (3, 3))
        self.assertEqual(openings(result), openings(self.whole))
        print("PASS: the room left out is asked for only while the request limit has a request")


class TheCorrectiveReply(unittest.TestCase):
    def corrected(self, reply, keep=True):
        model = walled_in(live())
        with patch.object(U, "call_llm", return_value=reply) as paid:
            result = R.detail(model, BRIEF, {"used": 0, "limit": 8}, done=DONE, requirements=[],
                              keep_unresolved=keep)
        return result, paid.call_count

    def test_a_corrective_reply_that_leaves_a_room_out_changes_nothing(self):
        empty, _ = self.corrected('{"rooms": []}')
        model = walled_in(live())
        ground = [r for r in model["floors"][GROUND]["rooms"]]
        reply = json.loads(as_drawn(json.dumps({"all_rooms": ground, "requested_ids": [r["id"] for r in ground]})))
        for row in reply["rooms"]:
            for door in row["doors"]:
                door["material"] = "steel"
        reply["rooms"].pop()
        result, calls = self.corrected(json.dumps(reply, ensure_ascii=False))
        self.assertEqual(calls, 1, "a corrective reply is not asked for again")
        self.assertEqual(result["floors"], empty["floors"], "drawn whole or not at all")
        self.assertNotIn("steel", {d.get("material") for f in result["floors"].values()
                                   for r in f["rooms"] for d in r["doors"]})
        print("PASS: a corrective reply that leaves a room out changes nothing, as before")

    def test_a_corrective_reply_that_is_not_json_no_longer_fails_the_plan(self):
        empty, _ = self.corrected('{"rooms": []}')
        result, calls = self.corrected("لا أستطيع.")
        self.assertEqual(calls, 1)
        self.assertEqual(result["floors"], empty["floors"])
        with patch.object(U, "call_llm", return_value="لا أستطيع."):
            with self.assertRaises(PlanError) as failed:
                R.detail(walled_in(live()), BRIEF, {"used": 0, "limit": 8}, done=DONE, requirements=[])
        self.assertEqual(failed.exception.code, "PLAN_DETAIL_INCOMPLETE")
        self.assertTrue(failed.exception.openings_drawn, "every room has its openings: the draft can be kept")
        print("PASS: a corrective reply that is not JSON is read as one that changes nothing")


if __name__ == "__main__":
    unittest.main(verbosity=2)
