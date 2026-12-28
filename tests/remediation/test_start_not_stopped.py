"""Reading step 1, release B (28 December 2026): what a rule of ACS's read in the customer's sentences ends no
start. He sees it once in the confirmation, his yes covers it, and what he typed in a box still decides.

Before it, 182 of 330 sample descriptions whose boxes said another land or storey count than their words did not
start with the quick generator, and 26 plain descriptions were told that they name nothing to design to.

Offline: no network, no paid calls.
Run: python3 tests/remediation/test_start_not_stopped.py
"""
from pathlib import Path
import sys
import unittest
from unittest.mock import patch
import uuid

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[1]))
sys.path.insert(0, str(HERE))

import acs_brief_check as BC  # noqa: E402
import acs_brief_reader as READER  # noqa: E402
import acs_designer_workspace as DW  # noqa: E402
import acs_plot_rules as PR  # noqa: E402
import acs_workspace_service as S  # noqa: E402
from acs_plan_review import PlanError  # noqa: E402

LINES = {"site_width_m": "عرض الأرض: %s م", "site_depth_m": "عمق الأرض: %s م", "level_count": "عدد الأدوار: %s",
         "building_width_m": "عرض المبنى: %s م", "building_depth_m": "عمق المبنى: %s م"}
LAND = "عرض الأرض: 20 م\nعمق الأرض: 30 م"


def rows(brief, **values):
    """The confirmed rows of the page's boxes, each on its own line of ``brief``."""
    out = []
    for metric, value in values.items():
        line = LINES[metric] % value
        start = brief.rindex(line)
        out.append({"id": "form-" + metric, "metric": metric, "operator": "equals", "expected": value,
                    "unit": "count" if metric == "level_count" else "m", "source": "requested", "source_id": "brief:form",
                    "source_span": {"start": start, "end": start + len(line)}, "evidence": line, "confirmed": True})
    return out


def quick(words, plot=None, seen=(), **values):
    values = {"site_width_m": 20, "site_depth_m": 30, "level_count": 2, **values}
    brief = "\n".join([words] + [LINES[k] % v for k, v in values.items()])
    return {"action": "generate", "job_id": str(uuid.uuid4()), "brief": brief, "requirements": rows(brief, **values), "option": "A",
            "confirmed": True, "expected_head": None, "max_provider_calls": 12, "building_type": "villa",
            **({"plot": plot} if plot else {}), **({"as_written": list(seen)} if seen else {})}


def code_of(call, *args):
    try:
        call(*args)
    except PlanError as exc:
        return exc.code, str(exc)
    return None, ""


class TheQuickStart(unittest.TestCase):
    WORDS = "فيلا على أرض 25 في 40 متر، دورين وملحق علوي وصالة"

    def test_a_difference_from_his_words_is_shown_and_his_yes_starts_it(self):
        command = quick(self.WORDS)
        doubts = S.quick_doubts(dict(command))
        self.assertTrue(doubts, "the land he wrote is not the land in the boxes")
        self.assertEqual(code_of(S.generation_command, dict(command))[0], doubts[0][0], "unseen, it is asked")
        seen = dict(command, as_written=[text for _, text in doubts])
        self.assertEqual(code_of(S.generation_command, seen), (None, ""))

    def test_his_yes_covers_only_what_he_was_shown(self):
        doubts = S.quick_doubts(dict(quick(self.WORDS)))
        self.assertGreater(len(doubts), 1, doubts)
        code, text = code_of(S.generation_command, quick(self.WORDS, seen=[doubts[0][1]]))
        self.assertEqual((code, text), doubts[1])

    def test_the_type_he_picked_is_the_type_the_land_is_read_for(self):
        words = "مبنى سكني لعائلة، نسكن الآن في شقة بعمارة"
        self.assertEqual(PR.dwelling(words, [], "villa"), PR.VILLA)
        self.assertNotEqual(PR.dwelling(words, []), PR.VILLA)
        self.assertEqual(PR.dwelling("فيلا دورين", [], "apartment"), PR.APARTMENTS)


class WhatHeWasShown(unittest.TestCase):
    """The page and the server word one difference each in its own way; his yes to one is his yes to the other."""

    def test_the_same_difference_in_other_words_is_the_same(self):
        shown = ["تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30» والحقول عرض الأرض 25 م وعمق الأرض 30 م. "
                 "صحّح أحدهما قبل التوليد."]
        self.assertTrue(BC.was_told("تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30 م» والحقول عرض الأرض 25 م "
                                    "وعمق الأرض 30 م. صحّح أحدهما قبل البدء.", shown))
        self.assertTrue(BC.was_told(shown[0].replace("× 30»", "× 30 متر»"), shown))
        for other in ("تعارض بين الوصف والحقول في أبعاد الأرض: الوصف يذكر «أرض 20 × 30 م» والحقول عرض الأرض 26 م وعمق الأرض 30 م. "
                      "صحّح أحدهما قبل البدء.", "تعارض بين الوصف والحقول في عدد الأدوار: الوصف يذكر «دورين» والحقل 3."):
            self.assertFalse(BC.was_told(other, shown), "another number or another subject was not shown")
        self.assertFalse(BC.was_told("تعارض بين الوصف والحقول", []))

    def test_two_differences_of_his_land_are_asked_in_one_text_and_his_yes_covers_both(self):
        words = "فيلا دورين على أرض 20 × 30 م، شارع شمالي عرضه 15 م، ارتداد أمامي 4 م"
        command = quick(words, {"streets": ["N"], "street_width_m": 20, "setbacks_m": {"N": 3}, "parking": {"placement": "none"}})
        code, text = code_of(S.generation_command, dict(command))
        self.assertEqual((code, text.count("تعارض بين الوصف")), ("BRIEF_FIELDS_CONFLICT", 2), text)
        self.assertEqual(code_of(S.generation_command, dict(command, as_written=[text])), (None, ""))
        one = text[:text.index("تعارض بين الوصف", 5)].strip()
        code, left = code_of(S.generation_command, dict(command, as_written=[one]))
        self.assertEqual((code, left.count("تعارض بين الوصف")), ("BRIEF_FIELDS_CONFLICT", 1), "the other was not shown")

    def test_one_side_of_the_land_that_repeats_his_words_is_said_with_the_other(self):
        command = quick("فيلا دورين على أرض 20 × 30 م", site_width_m=25)
        # the page marks the side that equals his words as his words confirmed, and the other as his box
        command["requirements"] = [dict(r, source_id=BC.CONFIRMED_ID) if r["metric"] == "site_depth_m" else r
                                   for r in command["requirements"]]
        said = BC.plot_conflict(command["brief"], command["requirements"])
        self.assertIn("عرض الأرض 25 م وعمق الأرض 30 م", said)
        only_words = [dict(r, source_id=BC.CONFIRMED_ID) for r in command["requirements"]]
        self.assertIsNone(BC.plot_conflict(command["brief"], only_words), "his words say nothing against his words")


class RoomsOfTheOptionHePicked(unittest.TestCase):
    """The villa option's usual 4 bedrooms are ACS's number: they never stand in the place of the 7 he wrote."""

    WORDS = "فيلا دورين فيها 7 غرف نوم"

    def held(self, source, expected, shown=()):
        row = next(r for r in BC.extract(self.WORDS) if r.get("metric") == "stated_room_count")
        option = {"id": "villa-bedroom", "metric": "room_count", "role": "bedroom", "expected": expected, "source_id": source}
        return S._held_otherwise(row, [option], {"brief": self.WORDS, "as_written": list(shown)})

    def test_only_a_number_that_says_the_same_or_that_he_typed_stands_for_his_words(self):
        clash = "تعارض بين الوصف والحقول في غرف النوم: الوصف يذكر 7 والحقل 4."
        self.assertFalse(self.held("brief:villa-program", 4), "his 7 stays in the review")
        self.assertTrue(self.held("brief:villa-program", 7))
        self.assertTrue(self.held("brief:villa-program", 4, [clash]), "a box he typed, and he was shown the difference")
        self.assertTrue(self.held("brief:form", 4), "his own row of the table")

    def test_a_flat_s_count_is_not_held_against_the_whole_building_s(self):
        words = "عمارة دورين كل دور شقتين، الشقة 3 غرف نوم"
        row = next(r for r in BC.extract(words) if r.get("metric") == "stated_room_count")
        option = [{"id": "option-A-bedroom", "metric": "room_count", "role": "bedroom", "expected": 12, "source_id": "brief:selected-option"},
                  {"id": "option-A-units", "metric": "unit_count", "expected": 4, "source_id": "brief:selected-option"}]
        self.assertTrue(S._held_otherwise(row, option, {"brief": words, "requirements": option}))

    def test_the_paid_request_names_one_number_of_rooms_as_confirmed(self):
        row = next(r for r in BC.extract(self.WORDS) if r.get("metric") == "stated_room_count")
        four = {"id": "villa-bedroom", "metric": "room_count", "role": "bedroom", "expected": 4, "source_id": "brief:villa-program"}
        self.assertTrue(S._beside_the_option(row, [four, row]))
        self.assertFalse(S._beside_the_option(row, [row]), "his words alone go as they are")
        self.assertFalse(S._beside_the_option(dict(row, source_id=BC.CONFIRMED_ID), [four]), "a row he confirmed is his")
        self.assertFalse(S._beside_the_option(row, [dict(four, role="bathroom")]))
        # Every paid request of the job: the plan's, and the repair of its layout.
        import acs_plan_bridge
        import acs_residential_generation as RG
        told = []

        def plan(prompt, *args, **kwargs):
            told.append(prompt)
            return {"building": {"floors": {}}}

        def repair(building, brief, requirements, *args, **kwargs):
            told.append(requirements)
            raise PlanError("STOP", "stop")

        with patch.object(acs_plan_bridge, "generate_candidate", plan), patch.object(RG, "prepare_layout", repair):
            code_of(S.generate_plan_candidate, self.WORDS, rows(self.WORDS + "\nعدد الأدوار: 2", level_count=2) + [four, row], "A", 12)
        self.assertEqual(len(told), 2)
        self.assertNotIn("stated_room_count", told[0])
        self.assertEqual([r["expected"] for r in told[1] if "room_count" in r["metric"]], [4])

    def test_the_quick_listing_hands_the_page_the_counts_read_in_his_words(self):
        words = "فيلا دورين فيها خمسه غرف نوم ومجلس"
        listed = DW.held_rows({"action": "design_rows", "brief": words, "quick": True, "as_written": True}, [])
        room, = [r["room"] for r in listed if "room" in r]
        self.assertEqual((room["count"], room["words"], "bedroom" in room["roles"]), (5, "خمسه غرف نوم", True))
        self.assertFalse([r for r in DW.held_rows({"action": "design_rows", "brief": words, "as_written": True}, []) if "room" in r])


class SetbacksReadInHisWords(unittest.TestCase):
    # The neighbour's lines leave no room for his own building.
    WORDS = "فيلا دورين مبناها 14 في 22 متر. ارتداد 9 م من كل الجهات"
    PLOT = {"streets": ["N"], "setbacks_m": {}, "parking": {"placement": "none"}}

    def command(self, **setbacks):
        return quick(self.WORDS, dict(self.PLOT, setbacks_m=setbacks), building_width_m=14, building_depth_m=22)

    def rules(self, **setbacks):
        c = self.command(**setbacks)
        return PR.resolve(c["plot"], c["brief"], c["requirements"], brief_words=True, chosen="villa")

    def test_they_give_way_and_the_plan_says_so(self):
        found = self.rules()
        self.assertIn("فلم نأخذ بها", found["assumptions"][0])
        self.assertIn(" 9 م", found["assumptions"][0])
        self.assertFalse(found.get("read_setbacks"))
        self.assertNotIn(9, [found["setbacks_m"][s] for s in PR.SIDES])

    def test_the_same_lines_typed_in_the_boxes_still_refuse(self):
        with self.assertRaises(PlanError) as caught:
            self.rules(N=9, S=9, E=9, W=9)
        self.assertIn(caught.exception.code, PR.SETBACK_REFUSALS)

    def test_he_is_told_before_the_start_and_asked_once(self):
        command = self.command()
        code, text = code_of(S.generation_command, dict(command))
        self.assertEqual(code, "BRIEF_SETBACKS_LEFT", text)
        self.assertTrue(text.startswith(PR.SETBACKS_LEFT), text)
        self.assertEqual(code_of(S.generation_command, dict(command, as_written=[text])), (None, ""))

    def test_when_the_land_is_too_small_without_them_he_is_told_the_real_reason(self):
        c = quick("فيلا دورين. ارتداد 9 م من كل الجهات", self.PLOT, building_width_m=19.9, building_depth_m=29.9)
        with self.assertRaises(PlanError) as caught:
            PR.resolve(c["plot"], c["brief"], c["requirements"], brief_words=True, chosen="villa")
        self.assertNotIn(" 9 ", str(caught.exception))
        self.assertNotIn("2 × 12", str(caught.exception), "not the area his neighbour's lines leave")

    def test_a_read_value_fills_no_box(self):
        words = "فيلا دورين على شارع شمالي عرضه 15 م. ارتداد أمامي 4 م"
        c = quick(words, {"streets": [], "setbacks_m": {"S": 2}, "parking": {"placement": "none"}})
        rules = PR.resolve(c["plot"], c["brief"], c["requirements"], brief_words=True, chosen="villa")
        self.assertTrue(rules.get("read_setbacks") and rules.get("read_streets"), rules)
        boxes = READER.plot_input(rules)
        self.assertEqual((boxes["streets"], boxes["setbacks_m"]), ([], {"S": 2}), "only what he typed comes back to his boxes")


class ALineOnlyRead(unittest.TestCase):
    """A building past a setback: refused for a line he typed, one question for a line only read in his words."""

    def outside(self, width=13.5, **read):
        rules = PR.resolve({"streets": ["N"], "setbacks_m": {"E": 3}, "parking": {"placement": "none"}},
                           LAND + "\nفيلا دورين", rows(LAND + "\nفيلا دورين", site_width_m=20, site_depth_m=30))
        rules.update(read)
        box = {"id": "hall", "name": "صالة", "role": "living", "rect": [6.0, 8.0, width, 10.0], "height": 3.2}
        model = {"meta": {}, "floors": {"g": {"rooms": [box]}}, "levels": [{"index": 0, "template": "g", "height": 3.2}]}
        return [f for f in PR.check(model, rules)[0] if f["code"] == "PLOT_OUTSIDE_ENVELOPE"]

    def test_typed_holds_and_read_is_asked(self):
        typed, = self.outside()
        self.assertNotIn("ask", typed)
        read, = self.outside(read_setbacks=["E"])
        self.assertEqual((read["ask"]["understood"], read["ask"]["tick"]), ("ارتداد الشرق 3 م", "أقبل موقع المبنى كما رُسم"))
        self.assertNotIn("ask", self.outside(read_setbacks=["W"])[0], "another side was read, this one was typed")
        self.assertNotIn("ask", self.outside(width=14.0, read_setbacks=["E"])[0], "past the land itself is no question")


class NothingSaid(unittest.TestCase):
    def test_words_that_name_a_storey_a_room_or_a_flat_are_a_description(self):
        for words in ("فيلا دورين", "غرفه وحده وحمام", "أبي أربع غرف نوم ومجلس كبير للعائلة", "عمارة بها شقق صغيرة للإيجار",
                      "بيت أرضي وملحق", "بيت بقبو", "بيت فيه بيسمنت", "مطعم على شارعين", "مستودع ٢٠×٣٠"):
            with self.subTest(words):
                self.assertTrue(DW.says_something(words))
                self.assertIsNone(DW.details_question(words, [], None))

    def test_words_that_only_name_the_building_are_asked_about(self):
        for words in ("مستودع", "أبغى مكتب إداري جميل ومريح", "مبنى تجاري حديث", "صمم لي مشروع مميز"):
            with self.subTest(words):
                self.assertFalse(DW.says_something(words))


class WhatTheDesignerIsTold(unittest.TestCase):
    def test_what_he_typed_is_an_order_and_what_was_read_is_not(self):
        brief = "بيت لنا، والجار عنده دور واحد\n" + LAND
        typed = rows(brief, site_width_m=20, site_depth_m=30)
        read = {"id": "level_count", "metric": "level_count", "expected": 1, "label": "عدد الأدوار", "shown": "1", "source_id": "brief:text",
                "evidence": "دور واحد"}
        told = DW.accepted_doubts(["سطر عُرض عليه"], [], typed + [read])
        self.assertTrue(all("عدد الأدوار" not in line for line in told["held"]) and any("20" in line for line in told["held"]), told)
        self.assertEqual([line for line in told["read"] if "الأدوار" in line], told["read"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
