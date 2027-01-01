"""The harness that scores the reading of descriptions (tests/reading): its verdict decides whether the
reading is switched on, so a wrong reading must never count as right and its money stop must hold over
crashes. No AI, no network: the replies come from the labels, and faults are planted in them.
Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_reading_harness.py
"""
from __future__ import annotations

import contextlib
import io
import json
import os
from pathlib import Path
import random
import re
import signal
import socket
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[2]
READING = ROOT / "tests" / "reading"
sys.path[:0] = [str(ROOT), str(READING)]
import acs_facts as F
import fake_reader as FAKE
import labels as L
import run_reading as R
import score as S

# The worked example of the build contract (3.3): ten labels, and a reply with two faults in it.
TEXT = """أرضنا 18 في 27 متر، والشارع من جهة الغرب عرضه 15 متر.
نريدها عمارة سكنية: أرضي و٣ أدوار فوقه، وبكل دور شقتان.
الشقة الواحدة فيها ٣ غرف نوم ومجلس ٤ × ٥٫٥.
مصعد واحد، ومن غير قبو، وصالة رياضة 40 م².
بيتنا الحالي فيه مسبح ولا نريد مثله."""
FLAT = {"scope": "flat", "scope_quote": "الشقة الواحدة"}
PLOT = {"kind": "plot", "w": 18, "d": 27, "quote": "أرضنا 18 في 27 متر"}
STREET = {"kind": "street", "side": "W", "width": 15, "quote": "والشارع من جهة الغرب عرضه 15 متر"}
STOREYS = {"kind": "storeys", "ground": 1, "above": 3, "quote": "أرضي و٣ أدوار فوقه"}
FLATS = {"kind": "flats", "value": 2, "quote": "وبكل دور شقتان", "scope": "floor", "scope_quote": "وبكل دور"}
BEDS = {"kind": "rooms", "role": "bedroom", "value": 3, "quote": "٣ غرف نوم", **FLAT}
MAJLIS = {"kind": "room_size", "role": "majlis", "w": 4, "d": 5.5, "quote": "ومجلس ٤ × ٥٫٥", **FLAT}
LIFT = {"kind": "element", "role": "lift", "state": "asked", "value": 1, "quote": "مصعد واحد"}
BASEMENT = {"kind": "basement", "state": "ruled_out", "quote": "ومن غير قبو"}
GYM = {"kind": "room_area", "role": "gym", "value": 40, "quote": "وصالة رياضة 40 م²"}
POOL = {"kind": "element", "role": "pool", "state": "ruled_out", "quote": "بيتنا الحالي فيه مسبح ولا نريد مثله"}
ALL = [PLOT, STREET, STOREYS, FLATS, BEDS, MAJLIS, LIFT, BASEMENT, GYM, POOL]
ROW = {"id": "own-1", "type": "apartment_building", "text": TEXT, "not_requests": [],
       "facts": [{**PLOT}, {**STREET}, {"kind": "storeys", "value": 4, "quote": STOREYS["quote"]}, {**FLATS}, {**BEDS}, {**MAJLIS}, {**LIFT},
                 {"kind": "basement", "value": 0, "quote": BASEMENT["quote"]}, {**GYM}, {**POOL}]}


# A home whose words tell the finer fields: an entrance, a share, a later wish, whose flat a room is in.
HOME_TEXT = """فيلا دورين، المدخل من الشمال. خمس غرف نوم، منها غرفتين ماستر، ومسبح نضيفه بعدين، ومصعد.
مساحة البناء 300 متر. شقة للوالد فيها صالتين وشقة للولد فيها مجلسين، ونسبة البناء 60%."""
HOME = {"storeys": {"kind": "storeys", "total": 2, "quote": "دورين"}, "entrance": {"kind": "entrance", "side": "N", "quote": "المدخل من الشمال"},
        "beds": {"kind": "rooms", "role": "bedroom", "value": 5, "quote": "خمس غرف نوم"},
        "masters": {"kind": "rooms", "role": "master_bedroom", "value": 2, "part_of": True, "quote": "منها غرفتين ماستر"},
        "pool": {"kind": "element", "role": "pool", "when": "later", "quote": "ومسبح نضيفه بعدين"}, "lift": {"kind": "element", "role": "lift", "quote": "ومصعد"},
        "area": {"kind": "building", "area": 300, "quote": "مساحة البناء 300 متر"},
        "living": {"kind": "rooms", "role": "living", "value": 2, "only": "شقة للوالد", "quote": "فيها صالتين"},
        "majlis": {"kind": "rooms", "role": "majlis", "value": 2, "only": "شقة للولد", "quote": "فيها مجلسين"},
        "share": {"kind": "coverage", "value": 60, "quote": "ونسبة البناء 60%"}}


def reply(facts, kind="apartment", quote="عمارة سكنية", left=()):
    return {"schema": "acs.facts/1", "building_type": kind, "type_quote": quote if kind else "", "facts": facts, "not_asked": list(left)}


def item(row, answer, seconds=3, cents=2.5):
    return {"row": row, "reading": F.check(row["text"], F.parse(json.dumps(answer, ensure_ascii=False))), "seconds": seconds, "cents": cents, "error": None}


def scored(row, answer):
    return S.score([item(row, answer)])


def without(fact, *names):
    return {k: v for k, v in fact.items() if k not in names}


def corpus():
    return [row for path in L.CORPUS for row in L.load(path)]


class TheLabels(unittest.TestCase):
    def test_every_label_is_in_the_shape_the_prompt_asks_for(self):
        self.assertEqual([(row["id"], L.problems(row)) for row in corpus() if L.problems(row)], [])

    def test_shops_he_refuses_make_no_mixed_building(self):
        flats = {"kind": "flats", "quote": "شقتين", "value": 2}
        for state, mixed in (("asked", True), ("ruled_out", False)):
            row = {"type": "apartment_building", "facts": [flats, {"kind": "element", "quote": "محلات", "role": "shop", "state": state}]}
            self.assertEqual("mixed_use" in L.types_of(row), mixed, state)

    def test_a_thing_kept_as_a_wish(self):
        """He is told a wish in his words. A thing without a name of ours says as much so; a room, a number, a place or a
        thing the review could have looked for is only named, and what he refuses may not end as a wish."""
        text = "فيلا فيها أقفال ذكية ومنور تهوية وبدون بانيو"
        element = lambda quote, role, state="asked", **more: {"kind": "element", "quote": quote, "role": role, "state": state, **more}
        row = {"id": "w", "text": text, "type": None, "not_requests": [], "facts": [
            element("أقفال ذكية", "other", name="أقفال ذكية"), element("ومنور تهوية", "light_well"), element("وبدون بانيو", "other", "ruled_out", name="بانيو")]}
        wish = lambda quote: {"kind": "wish", "quote": quote}
        out = scored(row, reply([wish("أقفال ذكية ومنور تهوية"), wish("وبدون بانيو")], None))
        self.assertEqual([out[k] for k in ("right", "named", "left", "wrong")], [1, 1, 1, 0])
        self.assertEqual(scored(row, reply([], None))["left"] + scored(row, reply([], None))["named"], 3)
        text = "نبي ٣ غرف ترجمة في الدور الثاني، وشاشة تسجيل في اللوبي، وغرفة ساونا"
        row = {"id": "w2", "text": text, "type": None, "not_requests": [], "facts": [
            {"kind": "rooms", "quote": "٣ غرف ترجمة في الدور الثاني", "role": "other", "name": "ترجمة", "value": 3, "scope": "storey:2", "scope_quote": "الدور الثاني"},
            element("وشاشة تسجيل", "other", name="شاشة تسجيل", scope="storey:0", scope_quote="في اللوبي"),
            {"kind": "rooms", "quote": "وغرفة ساونا", "role": "other", "name": "ساونا"}]}
        out = scored(row, reply([wish(f["quote"]) for f in row["facts"]], None))
        self.assertEqual([out[k] for k in ("right", "named", "left", "wrong")], [0, 3, 0, 0])

    def test_a_perfect_answer_to_the_330_is_scored_right(self):
        out = S.score([item(row, L.as_reply(row)) for row in corpus()])
        self.assertEqual((out["texts"], out["wrong"], out["left"]), (330, 0, 0))
        self.assertGreaterEqual(out["right"], 0.97 * out["facts"])
        self.assertLessEqual(out["asked"], 35)
        self.assertLessEqual(out["unscored"], 10)
        self.assertEqual(S.gate(out), (True, []))

    def test_a_correction_is_for_its_own_text_alone(self):
        name, place, _, why = L.CORRECTIONS[0]
        other = {"id": name, "type": "villa", "text": "نص آخر", "facts": [], "not_requests": []}
        self.assertIs(L.corrected(other), other)
        self.assertTrue(all(isinstance(c[3], str) and c[3] for c in L.CORRECTIONS), "a correction without its reason")

    def test_an_outside_file_brings_its_own_corrections(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "exam.jsonl"
            row = {"id": L.CORRECTIONS[0][0], "type": "villa", "text": "فيلا دورين", "facts": [{"kind": "storeys", "value": 3, "quote": "دورين"}], "not_requests": []}
            path.write_text(json.dumps(row, ensure_ascii=False) + "\n", encoding="utf-8")
            self.assertEqual(L.load(path), [row])
            path.with_suffix(".corrections.json").write_text(json.dumps([[row["id"], 0, {"value": 2}, "written so"]]), encoding="utf-8")
            self.assertEqual(L.load(path)[0]["facts"], [{"kind": "storeys", "value": 2, "quote": "دورين"}])


class TheVerdict(unittest.TestCase):
    def test_the_worked_example(self):
        answer = reply([PLOT, STREET, STOREYS, without(FLATS, "scope", "scope_quote"), BEDS, MAJLIS, LIFT, BASEMENT, POOL])
        out = scored(ROW, answer)
        self.assertEqual({k: out[k] for k in ("facts", *S.CLASSES)}, {"facts": 11, "right": 9, "asked": 1, "named": 1, "left": 0, "wrong": 0, "unscored": 0})
        self.assertEqual({one["fact"]["kind"]: one["state"] for one in S.Judged(ROW, item(ROW, answer)["reading"]).facts if one["state"] != "right"},
                         {"flats": "asked", "room_area": "named"})

    def one_fault(self, state, was, now, hard=None):
        """The label ``was`` lands in ``state`` when the answer says ``now``, and every other one stays right."""
        facts = [x for f in ALL for x in ([f] if f is not was else [now] if isinstance(now, dict) else now)]
        judged = S.Judged(ROW, item(ROW, reply(facts))["reading"])
        self.assertEqual([one["state"] for one in judged.facts], [state if f is was else "right" for f in ALL], now)
        self.assertEqual([x["why"] for x in judged.more], [])
        out = scored(ROW, reply(facts))
        self.assertEqual(out["hard"], {**dict.fromkeys(("plot", "storeys", "ruled_out"), 0), **dict.fromkeys(hard or (), 1)}, now)
        self.assertEqual((out["right"], out[state]), (10, 1))

    def test_a_fault_that_a_guard_sees_is_asked(self):
        for was, now in ((BEDS, {**BEDS, "quote": "٣ غرف نوم واسعة"}), (BEDS, {**BEDS, "value": 4}), (PLOT, {**PLOT, "w": 20}), (MAJLIS, {**MAJLIS, "d": 4}), (LIFT, {**LIFT, "role": "pool"}),
                         (FLATS, without(FLATS, "scope", "scope_quote")), (BEDS, {**BEDS, "scope": "floor"}), (BASEMENT, {**BASEMENT, "state": "asked"}),
                         (LIFT, {**LIFT, "state": "ruled_out"}), (STREET, {**STREET, "side": "E"})):
            self.one_fault("asked", was, now)

    def test_a_fault_that_no_guard_sees_is_wrong(self):
        for was, now, hard in ((MAJLIS, {**MAJLIS, "role": "majlis_men"}, ()), (GYM, {**without(GYM, "role", "value"), "kind": "building", "area": 40}, ()),
                               (MAJLIS, {**MAJLIS, "bound": "min"}, ()), (MAJLIS, without(MAJLIS, "d"), ()),
                               (FLATS, {**FLATS, "scope": "upper"}, ()), (GYM, {**GYM, "scope": "flat", "scope_quote": GYM["quote"]}, ()),
                               (GYM, {**GYM, "when": "optional"}, ()), (STREET, without(STREET, "side"), ()),
                               (PLOT, {**PLOT, "kind": "building"}, ("plot",)), (STOREYS, {"kind": "storeys", "total": 3, "quote": "و٣ أدوار"}, ("storeys",)),
                               (POOL, {**POOL, "role": "garden"}, ("ruled_out",))):
            self.one_fault("wrong", was, now, hard)

    def test_a_fact_that_is_missing_is_named_or_left(self):
        for was in (GYM, PLOT, LIFT):
            self.one_fault("named", was, [])
        self.one_fault("named", GYM, {**GYM, "only": "رياضة"})
        self.one_fault("wrong", PLOT, {**PLOT, "only": "أرضنا"}, ("plot",))
        beds, yard = {"kind": "rooms", "role": "bedroom", "value": 3, "quote": "3 غرف نوم"}, {"kind": "element", "role": "courtyard", "quote": "وحوش صغير"}
        row = {"id": "own-6", "type": "villa", "text": "فيلا فيها 3 غرف نوم وحوش صغير", "not_requests": [], "facts": [beds, yard]}
        out = scored(row, reply([beds], "villa", "فيلا"))       # nothing in his last words tells the code that a request was lost
        self.assertEqual((out["right"], out["left"], out["named"], out["wrong"]), (2, 1, 0, 0))

    def at_home(self, **now):
        """The score of the reading of HOME_TEXT where the facts named in ``now`` say something else."""
        row = {"id": "own-5", "type": "villa", "text": HOME_TEXT, "not_requests": [], "facts": [{**f} for f in HOME.values()]}
        judged = S.Judged(row, item(row, reply([{**f, **now.get(name, {})} for name, f in HOME.items()], "villa", "فيلا"))["reading"])
        self.assertEqual(judged.more, [])
        return scored(row, reply([{**f, **now.get(name, {})} for name, f in HOME.items()], "villa", "فيلا")), \
            {name: (one["state"], one["why"]) for name, one in zip(HOME, judged.facts) if one["state"] != "right" or one["why"]}

    def test_a_field_that_one_of_the_two_does_not_say_is_judged(self):
        self.assertEqual(self.at_home()[1], {})
        for name, field, value in (("entrance", "role", "guest"), ("beds", "part_of", True), ("masters", "part_of", None), ("pool", "when", "optional"),
                                   ("pool", "when", None), ("lift", "side", "N"), ("area", "what", "footprint"), ("living", "only", "شقة للولد"),
                                   ("living", "only", None), ("share", "bound", "max")):
            out, said = self.at_home(**{name: {field: value}})
            self.assertEqual((said, out["right"], out["wrong"]), ({name: ("wrong", field)}, 10, 1), (name, field, value))
        # his words of a part, where the label speaks of all: he is told them and nothing is measured, so it is not right and
        # not false. A storey count is held to all the same, and so is a line that says something else besides.
        out, said = self.at_home(beds={"only": "شقة للوالد"})
        self.assertEqual((said, out["right"], out["named"], out["wrong"]), ({"beds": ("named", "told of a part only")}, 10, 1, 0))
        for name, now, why in (("storeys", {"only": "فيلا"}, "only"), ("beds", {"only": "شقة للوالد", "when": "optional"}, "only, when")):
            out, said = self.at_home(**{name: now})
            self.assertEqual((said, out["wrong"]), ({name: ("wrong", why)}, 1), name)
        same = lambda label, line, levels=None: S.differs(label, {**label, **line}, levels)
        part = {"kind": "rooms", "role": "bathroom", "only": "شقة لوالدتي", "quote": "ودورة مياه"}
        self.assertEqual((same(part, {"scope": "storey:0"}), same({**part, "scope": "storey:1"}, {"scope": "storey:0"}), same({**part, "only": None}, {"scope": "storey:0", "only": None})),
                         ([], ["scope"], ["scope"]), "a part's storey is judged where the label says one")
        area, sides = HOME["area"], {"kind": "building", "w": 12, "d": 25}
        self.assertEqual((same(area, {"scope": "floor"}), same(area, {"scope": "floor"}, 1), same({**area, "what": "footprint"}, {"scope": "floor", "what": None}),
                          same(sides, {"scope": "floor"}), same(sides, {"what": "total"})), (["what"], [], [], [], ["what"]), "one storey is not the whole building")

    def test_what_differs_and_is_not_judged_is_printed_and_counted(self):
        for name, now in (("area", {"what": "total"}), ("living", {"only": "للوالد"}), ("entrance", {"role": "main"}), ("majlis", {"value": 2, "each": True})):
            out, said = self.at_home(**{name: now})
            field = next(k for k in now if k != "value")
            self.assertEqual((said, out["wrong"], out["extra"]["unjudged"]), ({name: ("right", field)}, 0, 1), now)

    def test_a_near_name_is_near_the_label_alone(self):
        def read(text, was, now, kind="villa"):
            fact = {"kind": "rooms", "quote": text, **was}
            row = {"id": "own-6", "type": kind, "text": text, "facts": [fact], "not_requests": []}
            line = {k: v for k, v in {**fact, **now}.items() if v is not None and k != "or"}
            one, = S.Judged(row, item(row, reply([line], None))["reading"]).facts
            return one["state"], one["near"]
        homes = "4 وحدات"
        for was in ("villa", "chalet", "studio"):
            self.assertEqual(read(homes, {"role": was, "value": 4}, {"kind": "flats", "role": None}, "compound"), ("right", True))
            for now in {"villa", "chalet", "studio"} - {was}:
                self.assertEqual(read(homes, {"role": was, "value": 4}, {"role": now}, "compound"), ("wrong", False), (was, now))
        rooms = {"role": "bedroom", "value": 4}
        self.assertEqual(read("4 غرف", rooms, {"role": "room"}), ("right", True))
        self.assertEqual(read("4 غرف", rooms, {"role": "room"}, "clinic"), ("wrong", False), "a room of a clinic is no bedroom")
        store = {"role": "store", "value": 4, "or": [{"role": "room"}]}
        self.assertEqual((read("4 غرف", store, {"role": "room"}), read("4 غرف", store, {"role": "bedroom"})), (("right", False), ("wrong", False)))

    def test_other_right_readings_of_the_330(self):
        # What a reader may say by the rules of the prompt, and what the labels had not foreseen.
        every = {row["id"]: row for row in corpus()}
        no_storey = lambda name, quote: {"kind": "element", "role": "other", "name": name, "state": "ruled_out", "quote": quote}
        for name, was, now in (("work-029", {"kind": "storeys"}, [no_storey("دور فوقه", "ولا ابي فيه اي دور فوقه")]), ("work-054", {"kind": "storeys"}, [no_storey("دور ثانى", "ومافيه دور ثانى")]),
                                     ("work-055", {"kind": "storeys"}, [no_storey("أدوار علوية", "وبدون أدوار علوية")]), ("work-014", {"kind": "storeys"}, [None, no_storey("أدوار علوية", "دون أي أدوار علوية")]),
                                     ("flats-109", {"role": "majlis"}, [{"role": "majlis_men"}]), ("home-025", {"role": "playground"}, [{"role": "other", "name": "نطيطه"}]),
                                     ("home-025", {"role": "bedroom"}, [{"value": 1, "only": "لنا", "quote": "غرفه لنا"}, {"value": 1, "only": "للعيال", "quote": "وغرفه للعيال"}]),
                                     ("work-069", {"kind": "room_size"}, [{"name": "مذاكره", "quote": "وغرفتين مذاكره زجاج وحده ٢×٣"}]),
                                     ("home-026", {"kind": "entrance"}, [{"role": "guest"}]), ("flats-069", {"role": "balcony"}, [{"side": "W"}]),
                                     ("work-012", {"kind": "building"}, [{"what": "footprint"}]), ("home-074", {"part_of": True}, [{"part_of": None}])):
            answer = L.as_reply(every[name])
            at = next(i for i, f in enumerate(answer["facts"]) if all(f.get(k) == v for k, v in was.items()))
            line = answer["facts"][at]
            new = [line if one is None else one if "kind" in one else {k: v for k, v in {**line, **one}.items() if v is not None} for one in now]
            answer["facts"][at:at + 1] = new
            out = scored(every[name], answer)
            self.assertEqual((out["wrong"], out["left"], out["named"], out["asked"]), (0, 0, 0, 0), (name, new))
        for name, kind, quote in (("flats-108", "apartment", "سكن موظفين"), ("work-027", "auto_workshop", "مركز صيانة"), ("work-028", "auto_workshop", "مغسلة سيارات"),
                                  ("home-087", "resort", "شاليه")):
            out = scored(every[name], {**L.as_reply(every[name]), "building_type": kind, "type_quote": quote})
            self.assertEqual(out["by_kind"]["type"]["right"], 1, name)

    def test_a_share_of_the_land_read_on_other_words_waits_for_a_reader(self):
        row = {"id": "own-7", "type": "villa", "text": HOME_TEXT, "not_requests": [], "facts": [HOME["area"]]}
        area, share = HOME["area"], HOME["share"]
        out = scored(row, reply([area, share], None))
        self.assertEqual((out["right"], out["wrong"], out["extra"]["no_label"]), (1, 0, 1))
        out = scored(row, reply([area, {**share, "quote": "مساحة البناء 300 متر. شقة للوالد فيها صالتين وشقة للولد فيها مجلسين، ونسبة البناء 60%"}], None))
        self.assertEqual((out["right"], out["wrong"], out["extra"]["no_label"]), (1, 0, 0), "beside the area it says no more")

    def test_a_request_found_only_in_what_he_did_not_ask_for_is_left(self):
        out = scored(ROW, reply([f for f in ALL if f is not GYM], left=[{"quote": GYM["quote"], "why": "comparison"}]))
        self.assertEqual((out["right"], out["left"], out["named"], out["wrong"]), (10, 1, 0, 0))

    def test_one_line_too_many_is_one_more_wrong(self):
        for extra, hard in (({**MAJLIS, "role": "majlis_men"}, 0), ({**BEDS, "value": 3, "only": "الشقة الواحدة"}, 0), ({**PLOT, "kind": "building"}, 0), ({**LIFT}, 0),
                            ({"kind": "basement", "state": "ruled_out", "quote": "غير قبو"}, 1)):
            out = scored(ROW, reply(ALL + [extra]))
            self.assertEqual((out["facts"], out["right"], out["wrong"], out["hard"]["ruled_out"]), (11, 11, 1, hard), extra)

    def test_a_thing_named_beside_its_own_right_size_is_no_fault(self):
        out = scored(ROW, reply(ALL + [{"kind": "rooms", "role": "majlis", "quote": "ومجلس", **FLAT}]))
        self.assertEqual((out["right"], out["wrong"], out["near"]), (11, 0, 1))
        out = scored(ROW, reply(ALL + [{"kind": "rooms", "role": "majlis", "quote": "ومجلس"}]))
        self.assertEqual((out["right"], out["wrong"]), (11, 1), "in the building, not in each flat")

    def test_what_is_unclear_or_not_asked_for_must_not_be_read(self):
        text = "فيلا فيها ملحق في السطح، وعندي 6 أولاد"
        row = {"id": "own-2", "type": "villa", "text": text, "facts": [{"kind": "unclear", "quote": "ملحق في السطح", "why": ""}],
               "not_requests": [{"quote": "6 أولاد", "why": "family"}]}
        right = reply([{"kind": "unclear", "about": "annex", "quote": "ملحق في السطح"}], "villa", "فيلا", [{"quote": "6 أولاد", "why": "family"}])
        out = scored(row, right)
        self.assertEqual((out["facts"], out["right"], out["wrong"]), (1, 1, 0), "the type alone is judged")
        out = scored(row, {**right, "facts": [{"kind": "annex", "state": "asked", "quote": "ملحق في السطح"}]})
        self.assertEqual((out["right"], out["wrong"]), (1, 1))
        out = scored(row, {**right, "facts": right["facts"] + [{"kind": "capacity", "role": "bedroom", "value": 6, "quote": "6 أولاد"}]})
        self.assertEqual((out["wrong"], out["extra"]["not_request"]), (1, 1))

    def test_a_number_of_the_words_beside_it_is_wrong(self):
        # The quote holds both numbers, so no guard sees which of them belongs to the thing.
        text = "فيلا فيها 3 غرف نوم و4 حمامات، أرض 500 متر والبناء 300 متر، ومن الشمال شارع 15 ومن الشرق شارع 20"
        beds, land = {"kind": "rooms", "role": "bedroom", "value": 3, "quote": "3 غرف نوم"}, {"kind": "plot", "area": 500, "quote": "أرض 500 متر"}
        street = {"kind": "street", "side": "N", "width": 15, "quote": "ومن الشمال شارع 15"}
        row = {"id": "own-4", "type": "villa", "text": text, "facts": [beds, land, street], "not_requests": []}
        self.assertEqual(scored(row, reply([beds, land, street], "villa", "فيلا"))["right"], 4)
        for n, now in enumerate(({**beds, "value": 4, "quote": "3 غرف نوم و4 حمامات"}, {**land, "area": 300, "quote": "أرض 500 متر والبناء 300 متر"},
                                 {**street, "width": 20, "quote": "ومن الشمال شارع 15 ومن الشرق شارع 20"})):
            out = scored(row, reply([now if i == n else f for i, f in enumerate((beds, land, street))], "villa", "فيلا"))
            self.assertEqual((out["right"], out["wrong"], out["hard"]["plot"]), (3, 1, int(n == 1)), now)

    def test_what_says_the_same_is_right(self):
        text = "فيلا دورين، 3 غرف نوم و2 غرف نوم في الملحق، ومجلس 4 × 5، ودورة مياه"
        row = {"id": "own-3", "type": "villa", "text": text, "not_requests": [], "facts": [
            {"kind": "storeys", "value": 2, "quote": "دورين"}, {"kind": "rooms", "role": "bedroom", "value": 5, "quote": "3 غرف نوم و2 غرف نوم"},
            {"kind": "room_size", "role": "majlis", "w": 4, "d": 5, "quote": "ومجلس 4 × 5"}, {"kind": "rooms", "role": "bathroom", "value": 1, "quote": "ودورة مياه"}]}
        facts = [{"kind": "storeys", "ground": 1, "above": 1, "quote": "دورين"}, {"kind": "rooms", "role": "bedroom", "value": 3, "quote": "3 غرف نوم"},
                 {"kind": "rooms", "role": "bedroom", "value": 2, "quote": "و2 غرف نوم"}, {"kind": "room_size", "role": "majlis", "w": 5, "d": 4, "quote": "ومجلس 4 × 5"},
                 {"kind": "element", "role": "wc", "state": "asked", "quote": "ودورة مياه"}]
        judged = S.Judged(row, item(row, reply(facts, "villa", "فيلا"))["reading"])
        states = [(one["fact"]["kind"], one["fact"].get("role"), one["state"], one["near"]) for one in judged.facts if one["state"] != "asked"]
        self.assertIn(("room_size", "majlis", "right", False), states)
        self.assertIn(("rooms", "bathroom", "right", True), states)
        self.assertEqual([s for s in states if s[2] != "right"], [])
        self.assertEqual(judged.more, [])

    def test_what_the_form_cannot_say_of_a_door_or_of_people(self):
        """A label must give people a room and has no field for whose door it is: a reading that says either is not wrong."""
        text = "حضانة لستين طفل، وباب للعمال من ورا، والقاعة تتسع ٤٠"
        row = {"id": "own-4", "type": "kindergarten", "text": text, "not_requests": [], "facts": [
            {"kind": "capacity", "role": "classroom", "value": 60, "quote": "لستين طفل"}, {"kind": "element", "role": "separate_entrance", "quote": "وباب للعمال من ورا"},
            {"kind": "capacity", "role": "majlis", "value": 40, "quote": "والقاعة تتسع ٤٠"}]}
        states = lambda people, door, hall=40: [one["state"] for one in S.Judged(row, item(row, reply([
            {"kind": "capacity", "value": people, "quote": "لستين طفل"}, {"kind": "entrance", "quote": "وباب للعمال من ورا", **door},
            {"kind": "capacity", "role": "majlis", "value": hall, "quote": "والقاعة تتسع ٤٠"}], None))["reading"]).facts]
        self.assertEqual(states(60, {"only": "للعمال"}), ["right"] * 3)
        self.assertEqual(states(70, {"side": "N"})[:2], ["asked", "wrong"])
        other = {**row, "facts": [{**row["facts"][1], "role": "other", "name": "باب"}]}
        judged = S.Judged(other, item(other, reply([{"kind": "entrance", "quote": "وباب للعمال من ورا", "only": "للعمال"}], None))["reading"])
        self.assertEqual((judged.facts[0]["state"], judged.facts[0]["near"], judged.more), ("right", True, []))
        doors = {"id": "own-5", "type": "office", "text": "باب خاص للمكتب وباب للشقة", "not_requests": [], "facts": [{"kind": "element", "role": "separate_entrance", "quote": "باب خاص للمكتب"}]}
        for quote, whose, right in (("باب خاص للمكتب", "للمكتب", True), ("باب خاص للمكتب وباب للشقة", "للشقة", False)):
            judged = S.Judged(doors, item(doors, reply([{"kind": "element", "role": "separate_entrance", "quote": quote, "only": whose}], None))["reading"])
            self.assertEqual(judged.facts[0]["state"] == "right", right, "another's door is not his")
        named = {**row, "facts": [{"kind": "capacity", "role": "majlis", "value": 40, "quote": "مجلس يتسع ٤٠"}], "text": "بيت فيه مجلس يتسع ٤٠"}
        judged = S.Judged(named, item(named, reply([{"kind": "capacity", "value": 40, "quote": "يتسع ٤٠"}], None))["reading"])
        self.assertNotEqual(judged.facts[0]["state"], "right", "he names the room, and the reading lost it")

    def test_the_type(self):
        for quote, state in (("عمارة سكنية", "asked"), ("نريدها", "wrong")):    # his words name another type; they name none
            self.assertEqual(scored(ROW, reply(ALL, "hotel", quote))["by_kind"]["type"][state], 1, quote)
        out = scored(ROW, reply(ALL, None))
        self.assertEqual((out["facts"], out["extra"]["no_type"]), (10, 1))

    def test_a_failed_reading_is_left_and_slow_and_one_never_tried_gives_no_verdict(self):
        failed = {"row": ROW, "reading": None, "seconds": 2, "cents": 8, "error": "ACS_UPSTREAM_TIMEOUT"}
        out = S.score([failed])
        self.assertEqual((out["failed"], out["facts"], out["left"], out["cents"]), (1, 10, 10, 8))
        self.assertGreater(out["seconds"]["p90"], 25)
        good = [item(ROW, reply(ALL))] * 9
        self.assertEqual(S.gate(S.score(good))[0], True)
        never = {**failed, "error": None, "seconds": None, "cents": 0}
        self.assertIsNone(S.gate(S.score(good + [never]))[0])
        self.assertEqual(S.gate(S.score(good + [failed]))[0], False)
        self.assertEqual(S.gate(S.score([]))[0], False)

    def test_a_line_on_words_no_label_covers_waits_for_a_reader(self):
        row = {**ROW, "facts": [f for f in ROW["facts"] if f["quote"] not in (GYM["quote"], POOL["quote"])]}
        out = S.score([item(row, reply(ALL))] * 9)
        self.assertEqual((out["wrong"], out["extra"]["no_label"], out["extra"]["no_label_hard"]), (0, 18, 9), "the pool he rules out is of the hard ones")
        self.assertEqual(S.gate(out), (None, []))
        self.assertEqual(S.gate(out, (0, 0)), (True, []))
        self.assertEqual(S.gate(out, (1, 1)), (False, ["wrong at most 1 %", "none wrong in plot, storeys or ruled out"]))
        many = S.score([item(ROW, reply(ALL))] * 60 + [item(row, reply(ALL))])
        self.assertEqual([S.gate(many, by_hand)[0] for by_hand in (None, (1, 0), (1, 1), (7, 0))], [None, True, False, False])
        slow = S.score([item(row, reply(ALL), seconds=40)])
        self.assertEqual(S.gate(slow), (False, ["nine of ten under 25 s"]), "no reader can save it")

    def test_one_wrong_plot_storey_or_refusal_fails_the_gate(self):
        good = [item(ROW, reply(ALL))] * 60
        for was, now in ((PLOT, {**PLOT, "kind": "building"}), (STOREYS, {"kind": "storeys", "total": 3, "quote": "و٣ أدوار"}), (POOL, {**POOL, "role": "garden"})):
            passed, missed = S.gate(S.score(good + [item(ROW, reply([now if f is was else f for f in ALL]))]))
            self.assertEqual((passed, missed), (False, ["none wrong in plot, storeys or ruled out"]))
        out = S.score(good + [item(ROW, reply([{**MAJLIS, "role": "majlis_men"} if f is MAJLIS else f for f in ALL]))])
        self.assertEqual((out["wrong"], S.gate(out)), (1, (True, [])), "one wrong size in 671 facts is under 1 %")

    def test_a_fault_in_every_fact_of_the_330_is_never_called_right(self):
        # What is still right says the same in other words: the storeys of each villa and of the villas, a flat
        # that is a studio, the height of a wall, the shops whose height may be clear or not. The numbers are fixed, so that a looser rule is seen.
        # Of ``kind`` two that were right are asked about: «القبو: لا» planted as a refused annex speaks against the rooms he puts in it.
        same = {"scope": 41, "kind": 16, "what": 5, "role": 2}
        perfect = [(row, L.as_reply(row)) for row in corpus()]
        whole = [(row, answer) for row, answer in perfect if all(one["state"] == "right" for one in S.Judged(row, item(row, answer)["reading"]).facts)]
        self.assertGreater(len(whole), 300)
        right = S.score([item(*one) for one in whole])["right"]
        for kind in [name for name, change in FAKE.FAULTS.items() if change]:
            spoiled = [(row, *FAKE.spoil(answer, kind, 1, "")) for row, answer in whole]
            planted = sum(n for _, _, n in spoiled)
            still = S.score([item(row, answer) for row, answer, _ in spoiled])["right"] - (right - planted)
            self.assertGreater(planted, 30, kind)
            self.assertEqual(still, same.get(kind, 0), "%s: %d planted" % (kind, planted))


class Answers(R.Fake):
    """A service that fails as told, text by text."""
    acts = ()

    def request(self, row):
        act = self.acts[int(row["id"][3:])]
        return {**super().request(row), **({"act": act} if act else {})}


class Paid(Answers):
    """The fake where a paid service would stand: its records are no dry run's."""
    live = True

    def __init__(self, service, effort):
        super().__init__(service)
        self.acts, self.name = (None,) * 40, "own %s %s" % (service, effort)


def rows(n):
    """n short texts of their own, with labels."""
    return [{"id": "own%d" % i, "type": "villa", "text": "فيلا فيها %d غرف نوم وصالة" % i, "not_requests": [],
             "facts": [{"kind": "rooms", "role": "bedroom", "value": i, "quote": "%d غرف نوم" % i}, {"kind": "rooms", "role": "living", "value": 1, "quote": "وصالة"}]}
            for i in range(3, 3 + n)]


def answers(*acts):
    out = Answers("text")
    out.acts = (None,) * 3 + acts + (None,) * 40
    return out


class TheRun(unittest.TestCase):
    def setUp(self):
        held = tempfile.TemporaryDirectory()
        self.addCleanup(held.cleanup)
        self.runs = Path(held.name) / "runs"
        self.runs.mkdir()
        self.said = []
        held = mock.patch.dict(os.environ)                     # a key of this machine is no part of a test
        held.start()
        self.addCleanup(held.stop)
        FAKE.without_keys()

    def folder(self, name="a"):
        out = self.runs / name
        out.mkdir(exist_ok=True)
        return out

    def run_(self, some, service, stop=5.0, name="a"):
        return R.run(some, self.folder(name), service, stop, self.said.append)

    def record(self, n, name="a"):
        return json.loads((self.runs / name / ("%d.json" % n)).read_text(encoding="utf-8"))

    def file(self, some, name="texts"):
        path = self.runs.parent / (name + ".jsonl")
        path.write_text("\n".join(json.dumps(row, ensure_ascii=False) for row in some), encoding="utf-8")
        return str(path)

    def main(self, *argv, code=0):
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err), mock.patch.dict(os.environ), \
                mock.patch.object(socket, "create_connection"), mock.patch.object(socket, "getaddrinfo"), \
                mock.patch.object(socket.socket, "connect", create=True), mock.patch.object(socket.socket, "connect_ex", create=True):
            try:
                got = R.main([str(a) for a in argv])
            except SystemExit as exc:
                got = exc.code
        self.assertEqual(got, code, err.getvalue())
        return out.getvalue() + err.getvalue()

    # ── money ──
    def test_every_way_to_fail_is_counted_and_only_what_was_not_sent_is_asked_again(self):
        some = rows(8)
        self.assertTrue(self.run_(some, answers(None, "refused", "die", None, "lost", "unsent", None, "too_long")))
        self.assertEqual([R.cents(self.record(n)) for n in range(1, 9)], [2.5, 2.5, 8.0, 2.5, 8.0, 0.0, 2.5, 0.0])
        self.assertEqual(R.spent(self.runs), 26.0)
        states = [(x["reading"] is not None, x["error"]) for x in R.items(some, self.folder())]
        self.assertEqual([read for read, _ in states], [True, False, False, True, False, False, True, False])
        self.assertEqual((states[1][1], states[5][1], states[7][1]), ("ACS_UPSTREAM_REFUSED", None, "FACTS_TOO_LONG"), "what was not sent was never tried")
        out = S.score(R.items(some, self.folder()))
        self.assertEqual((out["read"], out["failed"], out["not_read"], out["cents"]), (3, 4, 1, 26.0))
        self.assertNotIn("the line broke", json.dumps(self.record(5)), "an error's words are not kept")
        before = {n: self.record(n) for n in range(1, 9) if n != 6}
        self.assertTrue(self.run_(some, answers()))                 # the same folder again
        self.assertEqual({n: self.record(n) for n in before}, before)
        self.assertEqual((self.record(6)["error"], R.spent(self.runs)), (None, 28.5))

    def test_the_stop_is_the_sum_over_every_folder(self):
        some = rows(3)
        self.folder("other").joinpath("7.json").write_text(json.dumps({"text_key": "x", "state": "sent", "worst_cents": 8.0}), encoding="utf-8")
        self.folder("other").joinpath("8.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(R.spent(self.runs), 8.0 + R.UNKNOWN_CENTS)
        self.assertFalse(self.run_(some, answers(), stop=0.359))    # 28 + 8 passes 35.9
        self.assertEqual(list(self.folder().glob("*")), [])
        self.assertTrue(self.said[-1].startswith("[reading] ended by the money"))
        self.assertFalse(self.run_(some, answers(), stop=0.38))     # 28 + 8, then 30.5 + 8 passes 38
        self.assertEqual(R.spent(self.runs), 30.5)
        self.assertIn("[reading] 1/3 service=text chars=%d worst=8.0c spent=0.28$ stop=0.38$" % len(some[0]["text"]), self.said)
        self.assertTrue(self.run_(some, answers(), stop=5.0))       # the same folder goes on with a higher stop
        self.assertEqual(R.spent(self.runs), 35.5)

    def test_a_run_killed_after_the_request_left_is_never_cheaper(self):
        some = rows(2)
        script = "import sys; sys.path[:0]=%r\nfrom pathlib import Path\nimport test_reading_harness as T, run_reading as R\n" \
                 "if __name__ == '__main__': R.run(T.rows(2), Path(%r), T.answers('hang'), 5.0)\n" \
                 % ([str(ROOT), str(READING), str(Path(__file__).parent)], str(self.folder()))
        path = self.runs.parent / "killed.py"
        path.write_text(script, encoding="utf-8")
        # -u: the line is printed before the record is written; held back in a buffer, a kill right after the record lost it
        one = subprocess.Popen([sys.executable, "-u", str(path)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, start_new_session=True, cwd=str(ROOT))

        def kill():
            with contextlib.suppress(ProcessLookupError):
                os.killpg(one.pid, signal.SIGKILL)
        self.addCleanup(kill)
        until = time.monotonic() + 60
        while not (self.folder() / "1.json").exists() and one.poll() is None and time.monotonic() < until:
            time.sleep(0.05)
        self.assertIsNone(one.poll(), "the run ended by itself")
        kill()
        said = one.communicate()[0].decode()
        self.assertIn("[reading] 1/2 service=text", said)
        self.assertEqual((self.record(1)["state"], R.spent(self.runs)), ("sent", 8.0))
        self.assertTrue(self.run_(some, answers()))
        self.assertEqual((self.record(1)["state"], R.spent(self.runs)), ("sent", 10.5), "asked once, counted at the most")
        out = S.score(R.items(some, self.folder()))
        self.assertEqual((out["read"], out["failed"], out["not_read"]), (1, 1, 0))

    def test_crashes_at_any_moment_never_pass_the_stop(self):
        # A service in this process that charges up to the worst, and runs that die at random moments: what was
        # really paid stays inside the stop, and one folder never pays for a text twice.
        class Died(BaseException):
            pass

        some, chance = rows(30), random.Random(7)
        paid = {}

        class Runner:
            def run(self, target, kwargs, timeout_s):
                if chance.random() < 0.1:
                    raise Died                              # before it left
                price = chance.uniform(0, 8)
                paid[kwargs["text"]] = paid.get(kwargs["text"], []) + [price]
                if chance.random() < 0.15:
                    raise Died                              # after it left
                if chance.random() < 0.2:
                    raise RuntimeError("lost")
                return {"raw": "{}", "usage": {"cents": price, "seconds": 1} if chance.random() < 0.8 else None}

        with mock.patch("acs_generation_job.default_runner", lambda: Runner()):
            for turn in range(40):
                write = R._write

                def dying(path, record, chance=chance, write=write):
                    if chance.random() < 0.05:
                        path.with_suffix(".part").write_text("half", encoding="utf-8")
                        raise Died
                    write(path, record)
                with contextlib.suppress(Died), mock.patch.object(R, "_write", dying):
                    self.run_(some, answers(), stop=0.9, name="run%d" % (turn // 20))
                total = sum(sum(x) for x in paid.values())
                self.assertLessEqual(total, R.spent(self.runs) + 1e-9)
                self.assertLessEqual(R.spent(self.runs), 90 + 1e-9)
        self.assertGreater(R.spent(self.runs), 60)
        self.assertLessEqual(max(len(x) for x in paid.values()), 2, "one folder never pays for a text twice")

    def test_a_service_that_does_not_answer_ends_the_run(self):
        self.assertFalse(self.run_(rows(8), answers(*["unsent"] * 8)))
        self.assertEqual((len(R._records(self.folder())), R.spent(self.runs)), (3, 0))
        self.assertFalse(self.run_(rows(8), answers(*["lost"] * 8), name="b"))
        self.assertEqual((len(R._records(self.folder("b"))), R.spent(self.runs)), (3, 24.0))
        self.assertTrue(self.run_(rows(8), answers(), name="b"))     # goes on with the fourth
        self.assertEqual(R.spent(self.runs), 24.0 + 5 * 2.5)

    def test_a_folder_belongs_to_its_texts_and_its_service(self):
        some = rows(2)
        self.run_(some[:1], answers())
        for others, service in ((some[1:], answers()), (some[:1], R.Fake("design")), (some[:1], R.Fake("text", ("quote", 1.0)))):
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                self.run_(others, service)
        with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            R.items(some[1:], self.folder())
        self.assertEqual(R.spent(self.runs), 2.5)

    def test_two_runs_never_spend_at_once(self):
        with R._alone(self.runs), self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
            with R._alone(self.runs):
                pass
        path = self.file(rows(1))                              # and none stands where the others are not counted
        for out in (self.runs, self.runs / "a" / "b"):
            self.assertIn("refused", self.main("--texts", path, "--out", out, code=2))

    def test_the_paid_runs_stand_in_one_folder(self):
        path = self.file(rows(2))
        self.main("--texts", path, "--out", self.runs / "dry")
        live = lambda out, *more, code=0: self.main("--texts", path, "--out", out, "--live", "--stop-at", 1, *more, code=code)
        with mock.patch.dict(os.environ, {"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": ""}), mock.patch.object(R, "Live", Paid):
            self.assertIn("--new-runs", live(self.runs / "a", code=2), "a dry run is no mark of the money")
            self.assertFalse((self.runs / "a" / "1.json").exists())
            self.assertIn("spent=0.00$ in 2 folders", live(self.runs / "a", "--new-runs"), "what the dry run counts was never paid")
            self.assertIn("spent=0.05$", live(self.runs / "b"))
            self.assertIn("refused", live(self.runs / "c", "--new-runs", code=2))
            self.assertIn("refused", live(self.runs.parent / "elsewhere" / "a", code=2))
        self.assertEqual((R.spent(self.runs, live=True), R.spent(self.runs)), (10.0, 15.0))
        (self.runs / "b" / "1.json").write_text("{broken", encoding="utf-8")
        self.assertEqual(R.spent(self.runs, live=True), 7.5 + R.UNKNOWN_CENTS, "a record nobody can read may have been paid")

    # ── what leaves, and what is told ──
    def test_a_paid_run_does_not_start_here(self):
        path = self.file(rows(1))
        for env, more in (({"ACS_ENV": "test"}, ("--stop-at", 1)), ({"ACS_ENV": "", "CI": "true"}, ("--stop-at", 1)), ({"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": "true"}, ("--stop-at", 1)),
                          ({"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": ""}, ()), ({"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": ""}, ("--stop-at", 9.5)),
                          ({"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": ""}, ("--stop-at", 0)), ({"ACS_ENV": "", "CI": "", "GITHUB_ACTIONS": ""}, ("--stop-at", "nan"))):
            with mock.patch.dict(os.environ, env), mock.patch.object(R, "Live", side_effect=AssertionError("reached the service")):
                self.assertIn("refused", self.main("--texts", path, "--out", self.runs / "a", "--live", *more, code=2))
        self.assertFalse((self.runs / "a").exists())

    def test_a_dry_run_takes_the_keys_away_and_reaches_nothing(self):
        path, calls = self.file(rows(2)), []

        def refuse(*args, **kwargs):
            calls.append(1)
            raise AssertionError("the network was reached")
        with mock.patch.dict(os.environ, {"ANTHROPIC_API_KEY": "none", "OPENAI_API_KEY": "none", "ACS_TEXT_PROVIDER": "none"}), \
                mock.patch.object(FAKE, "asked_outside", []), mock.patch.object(R, "Live", side_effect=refuse), \
                mock.patch("urllib.request.urlopen", refuse), mock.patch("http.client.HTTPConnection.connect", refuse):
            said = self.main("--texts", path, "--out", self.runs / "a")
        self.assertIn("texts 2: read 2, failed 0", said)        # its worker refuses to answer beside a key
        self.assertIn("requests outside the fake: 0", said)
        self.assertEqual(calls, [])
        with mock.patch.object(FAKE, "asked_outside", []), mock.patch.object(R, "Fake", lambda *_: answers("call")):
            self.assertIn("requests outside the fake: 1", self.main("--texts", path, "--out", self.runs / "b"), "the worker counts too")
        with mock.patch.dict(os.environ, {"OPENAI_API_KEY": "none"}), self.assertRaises(RuntimeError), \
                mock.patch.object(FAKE, "shut_the_network"):
            FAKE.read_facts("نص", raw="{}")

    def test_replay_gives_the_same_score_and_asks_for_nothing(self):
        path = self.file(rows(3))
        first = self.main("--texts", path, "--out", self.runs / "a", "--fault", "drop:0.5")
        with mock.patch.object(R, "ask", side_effect=AssertionError("asked again")):
            again = self.main("--texts", path, "--replay", self.runs / "a")
        scores = [[line for line in said.splitlines() if not line.startswith(("[reading]", "requests"))] for said in (first, again)]
        self.assertEqual(*scores)
        self.assertIn("left", first)

    def test_a_fault_of_the_whole_reply_reaches_the_score(self):
        path = self.file(rows(2))
        self.assertIn("read 0, failed 2", self.main("--texts", path, "--out", self.runs / "a", "--fault", "cut:1"))
        slow = self.main("--texts", path, "--out", self.runs / "b", "--fault", "slow:1")
        self.assertIn("missed: nine of ten under 25 s", slow)
        self.main("--texts", path, "--out", self.runs / "c", "--fault", "colour:1", code=2)

    def test_a_hidden_run_tells_counts_alone(self):
        arabic = re.compile("[\u0600-\u06ff]")
        for name, more in (("texts", ("--hidden",)), ("unseen", ())):
            path = self.file(rows(2), name)
            said = self.main("--texts", path, "--out", self.runs / name, *more, "--fault", "number:1")
            self.assertNotRegex(said, arabic)
            self.assertNotIn("own", said)
            self.assertIn("gate: missed", said)
            self.assertRegex((self.runs / name / "details").read_text(encoding="utf-8"), arabic)
            self.assertNotRegex((self.runs / name / "score").read_text(encoding="utf-8"), arabic)
        beside = [p.name for p in self.runs.iterdir()]
        self.assertEqual(sorted(beside), [".lock", "texts", "unseen"])
        own = self.file(rows(1))
        self.assertNotIn("own", self.main("--texts", own, "--out", self.runs / "d", "--fault", "number:1"), "no file but the 330 shows its words by itself")
        self.assertRegex(self.main("--texts", own, "--replay", self.runs / "d", "--show"), arabic)
        self.assertNotRegex(self.main("--texts", self.file(rows(1), "unseen"), "--replay", self.runs / "d", "--show"), arabic)
        broken = self.runs.parent / "unseen.jsonl"
        broken.write_text("{فيلا", encoding="utf-8")
        said = self.main("--texts", broken, "--out", self.runs / "e", code=1)
        self.assertEqual(said.strip().splitlines()[-1], "[reading] failed: JSONDecodeError")
        self.assertNotRegex(said, arabic)

    def test_the_counts_name_nothing_that_is_his(self):
        text = "فيلا فيها غرفة في الدور السابع"
        room = {"kind": "rooms", "role": "bedroom", "quote": "غرفة", "scope": "storey:7", "scope_quote": "الدور السابع"}
        lines = R.summary(S.score([item({"id": "x", "type": "villa", "text": text, "facts": [room], "not_requests": []}, reply([room], None))]))
        self.assertIn("by_scope storey  facts 1  right 1", lines)
        odd = {"id": "own9", "type": "villa", "text": text, "not_requests": [],
               "facts": [{"kind": "سر", "quote": "فيلا"}, {"kind": "كنز", "quote": "غرفة"}, {"kind": "rooms", "role": "room", "scope": "سر", "quote": "غرفة"}]}
        said = self.main("--texts", self.file([odd]), "--out", self.runs / "a")
        self.assertNotRegex(said, "[\u0600-\u06ff]")
        self.assertIn("by_kind other shape  facts 2  unscored 2\n", said)
        self.assertIn("by_scope other shape  facts 1  unscored 1\n", said)

    def test_a_label_that_cannot_be_scored_stops_the_run_before_a_request(self):
        for odd in ({"facts": [{"kind": "سر"}]}, {"facts": [{"kind": "annex", "quote": None}]}, {"facts": [{"kind": "rooms", "role": ["سر"], "quote": "فيلا"}]}, {"not_requests": None}):
            path = self.file(rows(2) + [{**rows(1)[0], "id": "own9", **odd}])
            with mock.patch.object(R, "ask", side_effect=AssertionError("asked")):
                said = self.main("--texts", path, "--out", self.runs / "a", code=2)
            self.assertRegex(said, r"^\[reading\] refused: the labels of text 3 cannot be scored: [A-Za-z]+Error\n$")
        some = rows(2)
        some[1]["facts"].append({"kind": "rooms", "role": "kitchen", "quote": "مطبخ"})    # words that are not in his text
        self.assertIn("2 texts of 2, 1 of them with a label out of the prompt's shape", self.main("--texts", self.file(some), "--out", self.runs / "a"))

    def test_a_run_of_the_first_texts_gives_no_verdict(self):
        path = self.file(rows(3))
        said = self.main("--texts", path, "--out", self.runs / "a", "--first", 2, code=3)
        self.assertIn("gate: no verdict: 1 texts of the files were left out\n", said)
        self.assertIn("gate: passed", self.main("--texts", path, "--out", self.runs / "a"))

    def test_lines_on_no_label_wait_for_the_count_of_a_reader(self):
        some = rows(2)
        for row in some:
            row["facts"].pop()                                  # «وصالة» is read, and no label holds it
        path, folder = self.file(some), self.folder()
        for n, row in enumerate(rows(2), 1):
            R._write(folder / ("%d.json" % n), {"text_key": R.text_key(row["text"]), "by": "fake text", "state": "done", "usage": {"cents": 1}, "seconds": 1, "error": None,
                                                "raw": json.dumps(L.as_reply(row), ensure_ascii=False)})
        self.assertIn("gate: no verdict: 2 lines stand on no label and wait for a reader", self.main("--texts", path, "--out", folder))
        for count, verdict in (("0", "gate: passed"), ("1", "gate: missed: wrong at most 1 %")):
            self.assertIn(verdict, self.main("--texts", path, "--replay", folder, "--false", count))
        for count in ("3", "1:1", "x", "-1", "²"):
            self.assertIn("refused", self.main("--texts", path, "--replay", folder, "--false=" + count, code=2))
        self.assertIn("refused", self.main("--texts", path, "--out", folder, "--false", "0", code=2))
        scored = {"extra": {"no_label": 4, "no_label_hard": 2}}
        self.assertEqual([R._by_hand(words, scored) for words in ("0", "2:0", "3:1", "4:2")], [(0, 0), (2, 0), (3, 1), (4, 2)])
        for words in ("2", "3:0", "4:1"):                       # the two of plot, storeys or ruled out are among them, or are not told
            with self.assertRaises(SystemExit), contextlib.redirect_stderr(io.StringIO()):
                R._by_hand(words, scored)


if __name__ == "__main__":
    unittest.main(verbosity=2)
