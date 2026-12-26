"""Plan B7: the building type's own rules, the same on every path.

Owner rule «Same checks for every path»: a plan gets the same validation and review
whether it comes from the AI designer, the quick generator, an import or an edit.
The type packs (offices, shops, schools, mosques, hotels, clinics and hospitals), the
full life-safety check and the dwelling zoning ran only in the designer's sandbox;
acs_type_review now runs them in acs_plan_review.review() as the scope "type_rules".

These tests hold that:
- one plan of every pack gives the same shown findings through the designer, the
  quick generator, a chat edit and a plan read from the owner's file, with the same
  blocking verdict on the read file (readiness FB-01, D1-89: an upload is held to
  the same blocking set); a clinic is refused by every save during the trial;
- a shadow finding is kept under "type_rules_shadow", never shown, never blocking;
- a version already approved is never judged again: its findings are advisory;
- sizes are held between the finished inside faces of the walls, not on centrelines;
- the qibla is the great-circle bearing from the city the brief names; a city whose
  qibla depends on the site (Makkah) is said so, and no city is guessed;
- every shown text is plain Arabic, and every shown code has an Arabic name on the
  page (test_type_review_words.mjs holds the page's table);
- the rows of acs_type_scopes.json whose checks now run read as checked.

Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_type_review.py
"""
from __future__ import annotations

import copy
import json
import math
import re
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

# CI runs this file as `python3 tests/remediation/test_type_review.py` with no
# PYTHONPATH: the repository root and this folder go on the path, as in the other suites.
ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

import acs_agent_designer as AD  # noqa: E402
import acs_brief_check as BC  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_type_review as TR  # noqa: E402
import acs_typology_common as C  # noqa: E402
import acs_typology_mosque as MOSQUE  # noqa: E402
import acs_workspace_service as S  # noqa: E402
import typology_fixtures as TF  # noqa: E402
from acs_plan_bridge import admit_bound_chat_edit_candidate, existing_geometry_verifier  # noqa: E402
from acs_plan_lock_binding import PlanLockWorkspace  # noqa: E402
from acs_plan_store import SQLitePlanStore  # noqa: E402
from acs_plan_store_port import SQLitePlanStoreAdapter

HERE = Path(__file__).resolve().parent
FIXTURES = HERE / "fixtures"
PROJECT = "11111111-1111-4111-8111-111111111111"
ACTOR = "22222222-2222-4222-8222-222222222222"
JOB = "33333333-3333-4333-8333-333333333333"
RECEIPT = {"id": "44444444-4444-4444-8444-444444444444", "sha256": "0" * 64, "page": 0, "page_count": 1,
           "preview_sha256": "0" * 64, "mode": "preserve", "measurement_status": "needs_review"}
LATIN_WORD = re.compile(r"[A-Za-z]{2,}")
ARABIC = re.compile("[؀-ۿ]")


def corpus(case):
    models = json.loads((FIXTURES / "study_182" / "models.json").read_text(encoding="utf-8"))["models"]
    entry = next(m for m in models if m["case"] == case)
    return copy.deepcopy(entry["model"]), entry["brief"]


def fixture(path):
    return json.loads((FIXTURES / path).read_text(encoding="utf-8"))


def mosque(city=None):
    """The mosque fixture with no city of its own: its brief names it, or none."""
    model = TF.mosque()
    del model["meta"]["city"]
    if city:
        model["meta"]["city"] = city
    return model


# One plan of every pack, with its brief; the last has a blocking finding (one door out
# for a whole school storey: EGRESS_EXITS_SHORT).
PACKS = {
    "office": lambda: (TF.office(), "مبنى مكاتب في الرياض"),
    "retail": lambda: (TF.mixed_use(), "مبنى تجاري سكني: محلات في الأرضي وشقق فوقها"),
    "school": lambda: (TF.school(), "مدرسة بنين"),
    "mosque": lambda: (mosque(), "مسجد جامع"),
    "hotel": lambda: (TF.hotel(), "فندق"),
    "healthcare": lambda: (fixture("healthcare/clinic_compliant.json"), "عيادة"),
    "dwelling_zoning": lambda: corpus("villas-09"),
    "blocking": lambda: corpus("education-04"),
}


def store():
    temp = tempfile.TemporaryDirectory()
    db = SQLitePlanStore(Path(temp.name) / "plans.sqlite3")
    db.create_project(PROJECT, owner_id=ACTOR)
    return temp, SQLitePlanStoreAdapter(db)


def head_review(st):
    ws = S.workspace(st, PROJECT, ACTOR)
    return ws.review(ws.head)


def designer(model, brief):
    temp, st = store()
    with temp:
        DW.admit(st, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                      "resume_command": {"brief": brief, "action": "design"}},
                 AD.normalise_building(copy.deepcopy(model)))
        return head_review(st)


def generator(model, brief, receipt=None):
    temp, st = store()
    with temp:
        command = {"brief": brief, "requirements": []}
        if {"acs_stairs", "acs_context_details"} & set(model.get("meta") or {}):
            command["resume_job_id"] = JOB    # a saved plan already holds ACS's own stairs: a resumed job
        if receipt:
            command["source_id"] = receipt["id"]
        S._admit_generated(st, PROJECT, ACTOR, command, copy.deepcopy(model), S.workspace(st, PROJECT, ACTOR),
                           source_receipt=receipt, on_progress=None, note="البديل A")
        return head_review(st)


def nudged(model):
    """The same plan with one window moved 10 cm along its wall: a real edit that
    changes no size, no door and no use."""
    for floor in model["floors"].values():
        for room in floor["rooms"]:
            for window in room.get("windows") or []:
                if isinstance(window.get("offset"), (int, float)) and window["offset"] >= 0.3:
                    window["offset"] = round(window["offset"] - 0.1, 3)
                    return model
    raise AssertionError("no window to move")


def chat_edit(model, brief):
    ws = PlanLockWorkspace(existing_geometry_verifier)
    first = ws.propose(copy.deepcopy(model), brief=brief, requirements=[], expected_head=None, note="V1")
    edited = admit_bound_chat_edit_candidate(ws, [{"text": "حرّك النافذة قليلًا"}], expected_head=first.id,
                                             candidate=nudged(copy.deepcopy(model)))
    return ws.review(edited.id)


def shown(review):
    """(code, message, blocking) of every type-rule finding the owner reads."""
    out = [(i["code"], i["message"], True) for i in review["issues"] if i.get("scope") == "type_rules"]
    out += [(a["code"], a["message"], False) for a in review.get("advisories") or [] if a.get("scope") == "type_rules"]
    return sorted(out)


class EveryPathGivesTheSameFindings(unittest.TestCase):
    def test_one_plan_of_every_pack_through_the_four_paths(self):
        for pack, make in PACKS.items():
            with self.subTest(pack=pack):
                model, brief = make()
                ran = TR.review(model, brief)["packs"]
                if pack in ("blocking", "dwelling_zoning"):
                    self.assertIn("life_safety", ran)
                else:
                    self.assertIn(pack, ran)
                paths = {"chat edit": chat_edit(model, brief)}
                if pack == "healthcare":
                    # Closed during the trial (FB-01): the plan's own type is the last check
                    # of every save, so a clinic is not saved by the designer, the quick
                    # generator or a read file. Its pack still runs on the plan itself.
                    for name, save in (("designer", lambda: designer(model, brief)),
                                       ("generator", lambda: generator(model, brief)),
                                       ("read file", lambda: generator(model, brief, RECEIPT))):
                        with self.assertRaises(S.PlanError, msg=name) as refused:
                            save()
                        self.assertEqual(refused.exception.code, "TRIAL_TYPE_CLOSED", name)
                else:
                    paths["designer"] = designer(model, brief)
                    paths["generator"] = generator(model, brief)
                    paths["read file"] = generator(model, brief, RECEIPT)
                    self.assertTrue(paths["read file"].get("transcription"))
                first = shown(paths.get("designer") or paths["chat edit"])
                self.assertTrue(first, "the plan has type findings to compare")
                for name, review in paths.items():
                    self.assertEqual(review["scopes"]["type_rules"],
                                     "FAIL" if any(b for _, _, b in first) else "PASS", name)
                    # The owner's own drawing too: the same findings, the same blocking (D1-89).
                    self.assertEqual(shown(review), first, name)
                if pack == "blocking":
                    self.assertIn(("EGRESS_EXITS_SHORT", True), {(c, b) for c, _, b in first})
                    self.assertFalse(paths["generator"]["can_approve"])
                    self.assertFalse(paths["read file"]["can_approve"], "an upload is held to the same blocking set")
        print("PASS: the designer, the quick generator, a chat edit and a read file give the same type findings")


class WhatAFindingBecomes(unittest.TestCase):
    def test_two_close_doors_of_one_hall_are_one_exit_and_two_far_ones_two(self):
        # Until 26 Dec 2026 a hall's doors were one exit however far apart, and no showroom of one
        # hall could be approved.
        far = TF.building("car_showroom", (28, 22), [("ground", self.showroom(("W", 1.8), ("E", 1.2)), 1)])
        self.assertNotIn("EGRESS_EXITS_SHORT", [f["code"] for f in TR.findings(far, "معرض سيارات")[1]])
        rooms = self.showroom(("W", 1.8))
        rooms["hall"]["doors"].append(dict(rooms["hall"]["doors"][0], offset=3.0))
        model = TF.building("car_showroom", (28, 22), [("ground", rooms, 1)])
        original = copy.deepcopy(model)
        temp, st = store()
        with temp:
            DW.admit(st, PROJECT, ACTOR, {"id": JOB, "expected_head": None,
                                          "resume_command": {"brief": "معرض سيارات", "action": "design"}},
                     AD.normalise_building(model))
            ws = S.workspace(st, PROJECT, ACTOR)
            revision = ws.get(ws.head)
            doors = revision.model["floors"]["ground"]["rooms"][0]["doors"]
            self.assertEqual([(d["edge"], d["offset"], d["width"]) for d in doors],
                             [(d["edge"], d["offset"], d["width"]) for d in original["floors"]["ground"]["rooms"][0]["doors"]])
            result = S.view(st, PROJECT, ACTOR)
            self.assertFalse(result["authority"]["can_approve_concept"])
            report = ws.review(ws.head)
            for rows in (report["issues"], result["review_findings"], S.blocking_list(revision, report)):
                note, = [r for r in rows if r["code"] == "EGRESS_EXITS_SHORT"]
                self.assertIn("الحد الأدنى للمخارج في هذا الفحص 2", note["message"])
                self.assertIn("رصد الفحص مخرجًا واحدًا إلى الخارج", note["message"])
                self.assertIn("الأبواب التي بينها أقل من 10 م في فراغ واحد تُحسب مخرجًا واحدًا", note["message"])
                self.assertIn("أضف بابًا خارجيًا للأشخاص بعيدًا عن غيره", note["message"])

    @staticmethod
    def showroom(*doors):
        rooms = {"hall": TF.room("hall", "صالة العرض", "showroom", [1, 1, 24, 18])}
        for side, width in doors:
            TF.outside_door(rooms, "hall", side, width)
        TF.finish(rooms)
        return rooms

    def test_exit_message_distinguishes_a_sketch_internal_doors_and_an_upper_floor(self):
        rooms = {"a": TF.room("a", "البهو", "lobby", [1, 1, 12, 25]),
                 "b": TF.room("b", "الاستقبال", "lobby", [13, 1, 12, 25])}
        limits = {"travel_m": (60, 75), "single_exit": {0: 49}, "corridor_m": lambda _: 1.2}

        def words(provided):
            model = TF.building("hotel", (28, 30), [("ground", rooms, 1), ("upper", rooms, 1)])
            notes = [r for r in C.egress_findings(model, {"lobby": (1, "net")}, limits)
                     if r["code"] == "EGRESS_EXITS_SHORT"]
            self.assertEqual([(r["storey"], r["provided"], r["required"], r["severity"]) for r in notes],
                             [(0, provided, 3, "error"), (1, 0, 3, "error")])
            self.assertIn("أدراج الهروب", notes[1]["message"])
            return notes[0]["message"]

        self.assertIn("الفراغات المرشّحة", words(2))
        TF.connect(rooms, "a", "b")
        self.assertIn("لم يرصد الفحص", words(0))
        TF.outside_door(rooms, "a", "W")
        TF.outside_door(rooms, "b", "E")
        self.assertIn("المخارج المنفصلة إلى الخارج 2", words(2))

    def test_hotel_bedroom_keeps_access_checks_with_guest_guidance(self):
        # A guest's room that opens on the corridor is entered, whatever its role is called; one that
        # opens on nothing is told in a hotel's words, not a flat's (audit 25 Dec 2026).
        for kind, brief in (("hotel", "فندق"), ("فندق بوتيك", "فندق"), ("apartment", "عمارة سكنية")):
            for opens in (True, False):
                with self.subTest(kind=kind, opens=opens):
                    rooms = {"lobby": TF.room("lobby", "البهو", "lobby", [1, 1, 6, 5]),
                             "hall": TF.room("hall", "ممر", "corridor", [1, 6, 12, 3]),
                             "guest": TF.room("guest", "غرفة", "bedroom", [7, 1, 6, 5], unit_id="u")}
                    TF.connect(rooms, "lobby", "hall", 1.3)
                    if opens:
                        TF.connect(rooms, "guest", "hall", 1.2)
                    TF.outside_door(rooms, "hall", "W", 1.8)
                    TF.finish(rooms)
                    report = designer(TF.building(kind, (15, 12), [("ground", rooms, 1)]), brief)
                    notes = {r["room_ref"][1]: r["message"] for r in report["issues"]
                             if r["code"] == "RESIDENTIAL_ACCESS_DISCONNECTED"}
                    self.assertFalse(report["can_approve"])
                    self.assertEqual(set(notes), {"lobby"} if opens else {"lobby", "guest"})
                    if kind != "apartment":
                        self.assertIn("مدخل الفندق", notes["lobby"])
                    if opens:
                        continue
                    if kind == "apartment":
                        self.assertIn("هذه الشقة", notes["guest"])
                    else:
                        self.assertIn("تصنيف غرفة النزلاء", notes["guest"])
                        self.assertIn("الممر المشترك", notes["guest"])
                        self.assertNotIn("شقة", notes["guest"])

    def test_a_shadow_finding_is_kept_and_never_shown(self):
        model, brief = PACKS["school"]()
        result = generator(model, brief)
        shadow = result["type_rules_shadow"]
        self.assertTrue(shadow)
        for item in shadow:
            self.assertIn(item["code"], TR.SPEC["shadow_reasons"])
        codes = {c for c, _, _ in shown(result)}
        self.assertEqual(codes & {s["code"] for s in shadow}, set(), "a shadow code is never shown")
        self.assertLessEqual(codes, TR.SHOWN)
        print("PASS: a finding that ever fired falsely is kept under type_rules_shadow, not shown")

    def test_every_code_is_blocking_advisory_or_shadow_with_a_reason(self):
        spec = TR.SPEC
        every = set().union(*map(set, spec["pack_codes"].values()))
        self.assertEqual(TR.BLOCKING & TR.ADVISORY, set())
        self.assertEqual(set(spec["shadow_reasons"]) & TR.SHOWN, set())
        self.assertEqual(every - TR.SHOWN - set(spec["shadow_reasons"]), set(), "a code with no verdict")
        self.assertEqual(TR.SHOWN - every, set(), "a verdict for a code no pack gives")
        self.assertLessEqual(set(spec["blocking_withheld"]), TR.ADVISORY, "a withheld code is told, not hidden")
        print("PASS: every code of every pack has a verdict, every shadow code its reason")

    def test_a_version_already_approved_is_not_judged_again(self):
        model, brief = PACKS["blocking"]()
        ws = PlanLockWorkspace(existing_geometry_verifier)
        rev = ws.propose(model, brief=brief, requirements=BC.extract(brief), expected_head=None, note="V1")
        before = ws.review(rev.id)
        self.assertIn("EGRESS_EXITS_SHORT", [i["code"] for i in before["issues"]])
        # Approved before the rule blocked (a version published earlier): it stays approved.
        with patch.object(TR, "BLOCKING", frozenset()):
            self.assertTrue(ws.review(rev.id)["can_approve"])
            ws.approve(rev.id, expected_head=rev.id, actor_label="owner", confirmed=True,
                       acknowledge_concept_only=True)
        after = ws.review(rev.id)
        self.assertTrue(after["can_approve"], after["issues"])
        self.assertEqual([i for i in after["issues"] if i.get("scope") == "type_rules"], [])
        self.assertIn("EGRESS_EXITS_SHORT", [a["code"] for a in after["advisories"]])
        print("PASS: an approved version's type findings read as advisory")

    def test_the_review_holds_clear_sizes_not_centrelines(self):
        # A hotel room drawn 4.4 x 4.4 m on its wall centrelines with 0.2 m walls is
        # 4.2 x 4.2 m clear: on centrelines it would pass a 4.3 m minimum side.
        model = TF.hotel()
        rooms = [r for f in model["floors"].values() for r in f["rooms"]]
        room = next(r for r in rooms if r.get("role") == "guest_room")
        with C.measured_clear(model):
            clear = C.sides(room)
        self.assertLess(max(clear), max(room["rect"][2], room["rect"][3]))
        self.assertEqual(C.sides(room), (room["rect"][2], room["rect"][3]), "outside the review, as drawn")
        print("PASS: the packs measure between the finished inside faces inside the review")

    def test_a_block_of_flats_is_held_to_the_dwelling_stair_rule(self):
        # The quick generator's three-storey block of flats has no meta.type: read as
        # an assembly floor of more than 49 people it was told to have two stairs.
        flat = lambda i: {"id": "flat_%d" % i, "role": "living", "rect": [11 * i, 0, 11, 22], "doors": []}
        stair = {"id": "stair", "role": "stairs", "rect": [22, 0, 3, 6], "doors": []}
        model = {"site": {"w": 30, "d": 30}, "floor_height": 3.2,
                 "levels": [{"index": i, "template": "typ"} for i in range(3)],
                 "floors": {"typ": {"rooms": [flat(0), flat(1), stair]}}}
        flats = [f["code"] for f in TR.findings(model, "عمارة سكنية من ثلاثة أدوار")[1]]
        other = [f["code"] for f in TR.findings(model, "مبنى من ثلاثة أدوار")[1]]
        self.assertNotIn("EXIT_COUNT", flats)
        self.assertIn("EXIT_COUNT", other)
        # With no type said, the bedrooms drawn make it homes (a confirmed program's job).
        homes = copy.deepcopy(model)
        homes["floors"]["typ"]["rooms"] += [dict(flat(0), id="bed_%d" % i, role="bedroom", rect=[25, 6 * i, 4, 5])
                                            for i in range(2)]
        self.assertNotIn("EXIT_COUNT", [f["code"] for f in TR.findings(homes, "")[1]])
        self.assertNotIn("meta", model, "the plan itself is not changed")
        print("PASS: a block of flats the brief names is held to the dwelling stair rule")


class TheQibla(unittest.TestCase):
    @staticmethod
    def bearing(lat, lon):
        # The initial great-circle course to the Kaaba, written here on its own.
        p1, p2, dl = math.radians(lat), math.radians(21.4225), math.radians(39.8262 - lon)
        return math.degrees(math.atan2(math.sin(dl) * math.cos(p2),
                                       math.cos(p1) * math.sin(p2) - math.sin(p1) * math.cos(p2) * math.cos(dl))) % 360

    def test_the_city_the_brief_names_gives_the_bearing(self):
        for brief, city in (("مسجد جامع بالرياض", "الرياض"), ("مسجد في جدة", "جدة"),
                            ("مسجد في حي بالمدينة المنورة", "المدينة المنورة")):
            with self.subTest(brief=brief):
                model = mosque()
                self.assertEqual(TR.city_of(model, brief), city)
                q = MOSQUE.resolve_qibla(model, {"city": city})
                self.assertAlmostEqual(q["bearing_deg"], self.bearing(*MOSQUE.CITY_COORDS[city]), delta=0.05)
                codes = {i["code"] for i in TR.review(model, brief)["advisory"]}
                self.assertNotIn("MOSQUE_QIBLA_UNKNOWN", codes)
        print("PASS: «مسجد جامع بالرياض» takes the bearing from Riyadh to the Kaaba")

    def test_no_city_is_guessed(self):
        model = mosque()
        for brief in ("مسجد جامع", "مسجد في وسط المدينة"):
            with self.subTest(brief=brief):
                self.assertIsNone(TR.city_of(model, brief))
                unknown = [a for a in TR.review(model, brief)["advisory"] if a["code"] == "MOSQUE_QIBLA_UNKNOWN"]
                self.assertEqual(len(unknown), 1)
        makkah = [a for a in TR.review(model, "مسجد في مكة المكرمة")["advisory"] if a["code"] == "MOSQUE_QIBLA_UNKNOWN"]
        self.assertEqual([a["message"] for a in makkah], [TR.SPEC["qibla_city_unknown_ar"] % "مكة المكرمة"])
        stated = mosque(city="جدة")
        self.assertEqual(TR.city_of(stated, "مسجد بالرياض"), "جدة", "the plan's own city comes first")
        print("PASS: a brief with no city, or Makkah, says the qibla was not worked out")


class PlainArabic(unittest.TestCase):
    def test_every_shown_text_is_plain_arabic(self):
        models = [make() for make in PACKS.values()]
        data = json.loads((FIXTURES / "study_182" / "models.json").read_text(encoding="utf-8"))["models"]
        models += [(m["model"], m["brief"]) for m in data]
        models += [(fixture("healthcare/hospital_compliant.json"), "مستشفى")]
        count = 0
        for model, brief in models:
            result = TR.review(model, brief)
            for item in result["blocking"] + result["advisory"]:
                count += 1
                self.assertRegex(item["message"], ARABIC)
                self.assertEqual(LATIN_WORD.findall(item["message"]), [], item["code"] + ": " + item["message"])
            for item in result["advisory"]:
                if item["code"] in TR.SPEC["assumption_codes"]:
                    self.assertTrue(item["message"].endswith(TR.SPEC["assumption_ar"]), item["message"])
        self.assertGreater(count, 50)
        print("PASS: %d shown type findings, plain Arabic, an assumption said as one" % count)


class TheRowsItChecks(unittest.TestCase):
    def test_rows_whose_checks_ran_read_checked(self):
        model, brief = PACKS["office"]()
        result = generator(model, brief)
        rows = {r["id"]: r["status"] for r in result["type_scope"]["rows"]}
        self.assertEqual((rows["exits"], rows["corridors"]), ("CHECKED", "CHECKED"))
        self.assertEqual(rows["office_occupancy"], "NOT_CHECKED", "the density needs an employees count")
        self.assertEqual(rows["toilets"], "NOT_CHECKED", "its fixture codes stay shadow")
        # Storey exits alone do not check «مخارج الطوارئ ومسافة الهروب»: no escape distance.
        model, brief = PACKS["healthcare"]()     # closed during the trial (FB-01): not saved, so the edit path
        rows = {r["id"]: r["status"] for r in chat_edit(model, brief)["type_scope"]["rows"]}
        self.assertEqual(rows["exits"], "NOT_CHECKED")
        self.assertEqual((rows["exam_rooms"], rows["clinical_flows"]), ("CHECKED", "CHECKED"))
        print("PASS: exits and corridors of an office read checked, its density and toilets do not")


if __name__ == "__main__":
    unittest.main(verbosity=2)
