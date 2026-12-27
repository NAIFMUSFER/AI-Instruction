"""B0: the plans study as regression tests.

tests/remediation/fixtures/study_182/cases.jsonl holds one line per plan of the
plans study (182 published or real plans in 8 groups). Each line is a short brief in
Arabic, written the way a Saudi client would type it, from that plan's own facts
(type, plot, storeys, rooms, counts), and what a correct reader of that brief holds:

- ``program``: the building type the server should read (acs_programs.json ids, or
  an id a plan item adds, such as mosque or istiraha in B2);
- ``dwelling``: what acs_residential_access reads from the brief alone;
- ``rows``: the rows acs_brief_check.extract should hold (plot, storeys, counts,
  sizes, spaces), and ``not_rows``: rows it should not hold;
- ``unsupported``: what ACS should say it cannot draw yet, in the user's words.

The expectations come from the plans, not from what the code does today. When the
code falls short because of a known gap, the expectation carries ``xfail_until``:
the plan item that fixes it (B2, B4, B5 ...), or UNPLANNED for a slip no item names
yet. An unmarked expectation must hold. A marked one that starts holding is a fix:
the test then fails and asks for the marker to be removed, so the corpus keeps up
with the code. Plans with too few facts are kept as ``skipped`` lines with a reason.

fixtures/study_182/models.json holds 20 small rectangular models from the same plans
(two or three a group), each a valid ACS model, with what the plan review gives today:
can_approve, its error and advisory codes (and which errors are only asked about), and
the scopes it does not pass. A change there must be deliberate: rerun with --update-baseline and commit the file.

No network and no paid calls: the reader, the type detection and the review are
local. Run: ACS_ENV=test PYTHONPATH=.:tests/remediation python3 tests/remediation/test_study_corpus.py
"""
from __future__ import annotations

from collections import Counter, defaultdict
import json
import os
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ACS_ENV", "test")

import acs_brief_check as BC  # noqa: E402
import acs_programs  # noqa: E402
import acs_validate  # noqa: E402
from acs_plan_bridge import existing_geometry_verifier  # noqa: E402
from acs_plan_review import PlanWorkspace  # noqa: E402
from acs_residential_access import dwelling_kind  # noqa: E402
from acs_understand import detect_type  # noqa: E402  (the server's type detection)

FIXTURES = ROOT / "tests" / "remediation" / "fixtures" / "study_182"
CASES_FILE = FIXTURES / "cases.jsonl"
MODELS_FILE = FIXTURES / "models.json"

GROUPS = {"villas": 34, "apartments": 22, "offices": 18, "industrial": 18,
          "health": 22, "education": 23, "commercial": 21, "hospitality": 24}
# Plan items of the plans study (B before launch, M first month, L later), or a slip
# no item names yet.
MARKER = re.compile(r"^(?:[BML]\d{1,2}|UNPLANNED)$")
# Ids a plan item adds: an expectation naming one must carry that item's marker.
PLANNED_PROGRAMS = {"mosque", "event_hall", "istiraha", "bank_branch", "auto_showroom", "auto_workshop",
                    "cold_store"}
DWELLINGS = {"single_dwelling", "apartments", "non_dwelling", "villa_with_units"}
UPDATE_BASELINE = "--update-baseline" in sys.argv
if UPDATE_BASELINE:
    sys.argv.remove("--update-baseline")


def load_cases():
    with CASES_FILE.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


# ── what the code reads from a brief, with no network ────────────────────────
def program_of(brief):
    return detect_type(brief)


def dwelling_of(brief):
    """The server's reading before any room is drawn: the detected type is the
    model's meta.type (acs_workspace_service), and no row is confirmed yet."""
    return dwelling_kind({"meta": {"type": program_of(brief)}, "floors": {}, "levels": []}, brief, [])


def unsupported_of(brief):
    """What ACS says, from the brief text alone, that it cannot draw yet.

    B6 wired the shared word list: acs_brief_check.not_done lists, in the user's
    words, the shapes drawn straight (B4, metric stated_shape) and the elements not
    drawn yet (B6, stated_unsupported, acs_brief_check.UNSUPPORTED_WORDS), as the
    workspace, the paid-run dialog and report.md show them. B11 (a plot that is not
    a rectangle) is wired too: a plot whose shape the brief names («أرض شبه منحرف»،
    «أرض مثلثة») and a plot read as the rectangle inside it say so in the owner's
    words. An ``unsupported`` expectation still marked waits on a word these do not
    hold yet."""
    rows = BC.extract(brief)
    said = [r["label"] for r in BC.not_done(rows)]
    return said + [r["evidence"] for r in rows
                   if (r["metric"] == BC.SHAPE_METRIC and r.get("kind") == "plot")
                   or (r["metric"] == "stated_plot_m" and r.get("not_rectangle"))]


# ── matching ──────────────────────────────────────────────────────────────────
def _close(a, b):
    return isinstance(a, (int, float)) and not isinstance(a, bool) and abs(float(a) - float(b)) <= 0.01


def row_matches(want, row):
    for key, value in want.items():
        if key == "xfail_until":
            continue
        got = row.get(key)
        if key == "sides":
            if not isinstance(got, (list, tuple)) or len(got) != len(value):
                return False
            if not all(_close(g, w) for g, w in zip(sorted(got), sorted(value))):
                return False
        elif key == "words":
            have = {BC.plain(w) for w in got or []}
            if not all(BC.plain(w) in have for w in value):
                return False
        elif isinstance(value, (int, float)) and not isinstance(value, bool):
            if not _close(got, value):
                return False
        elif got != value:
            return False
    return True


def describe(want):
    return ", ".join("%s=%s" % (k, v) for k, v in want.items() if k != "xfail_until")


def check_case(case):
    """[(what, holds, marker)] for every expectation of one case."""
    brief = case["brief"]
    out = []
    spec = case["program"]
    got = program_of(brief)
    holds = got in spec["any_of"] if "any_of" in spec else got not in spec["none_of"]
    out.append(("program %s (read %s)" % (spec.get("any_of") or {"none_of": spec["none_of"]}, got),
                holds, spec.get("xfail_until")))
    if "dwelling" in case:
        got = dwelling_of(brief)
        out.append(("dwelling %s (read %s)" % (case["dwelling"]["is"], got), got == case["dwelling"]["is"],
                    case["dwelling"].get("xfail_until")))
    rows = BC.extract(brief)
    for want in case.get("rows", []):
        out.append(("row " + describe(want), any(row_matches(want, r) for r in rows), want.get("xfail_until")))
    for want in case.get("not_rows", []):
        out.append(("no row " + describe(want), not any(row_matches(want, r) for r in rows),
                    want.get("xfail_until")))
    flags = [BC.plain(f) for f in unsupported_of(brief)]
    for want in case.get("unsupported", []):
        words = BC.plain(want["words"])
        out.append(("says it cannot draw «%s»" % want["words"], any(words in f for f in flags),
                    want.get("xfail_until")))
    return out


_RESULTS = None


def results():
    global _RESULTS
    if _RESULTS is None:
        _RESULTS = {c["id"]: check_case(c) for c in load_cases() if "skipped" not in c}
    return _RESULTS


def summary():
    cases = load_cases()
    res = results()
    clean = [cid for cid, out in res.items() if all(ok and not mark for _, ok, mark in out)]
    by_item = Counter()            # expectations still waiting for each item
    cases_by_item = defaultdict(set)
    fixed, unexpected = [], []
    for cid, out in res.items():
        for what, ok, mark in out:
            if mark and not ok:
                by_item[mark] += 1
                cases_by_item[mark].add(cid)
            elif mark and ok:
                fixed.append("%s: %s [%s]" % (cid, what, mark))
            elif not ok:
                unexpected.append("%s: %s" % (cid, what))
    skipped = [c["id"] for c in cases if "skipped" in c]
    held = sum(1 for out in res.values() for _, ok, mark in out if ok and not mark)
    return {"total": len(cases), "evaluated": len(res), "skipped": skipped, "clean": clean,
            "expectations": sum(len(out) for out in res.values()), "held": held,
            "by_item": by_item, "cases_by_item": cases_by_item, "fixed": fixed, "unexpected": unexpected}


def print_summary():
    s = summary()
    lines = ["", "study corpus: %d plans, %d evaluated, %d skipped (%s)"
             % (s["total"], s["evaluated"], len(s["skipped"]), ", ".join(s["skipped"])),
             "  expectations: %d, held today: %d" % (s["expectations"], s["held"]),
             "  cases passing in full (nothing marked): %d" % len(s["clean"]),
             "  xfail (expectations waiting, by plan item):"]
    order = sorted(s["by_item"], key=lambda m: (m == "UNPLANNED", m[0], int(m[1:]) if m[1:].isdigit() else 0))
    for mark in order:
        lines.append("    %-9s %3d expectations in %3d cases" % (mark, s["by_item"][mark], len(s["cases_by_item"][mark])))
    lines.append("  fixed (marker to remove): %d" % len(s["fixed"]))
    lines += ["    " + f for f in s["fixed"]]
    lines.append("  unexpected failures: %d" % len(s["unexpected"]))
    lines += ["    " + u for u in s["unexpected"]]
    print("\n".join(lines))


class Fixture(unittest.TestCase):
    def test_one_line_per_plan_of_the_study(self):
        cases = load_cases()
        ids = [c["id"] for c in cases]
        self.assertEqual(len(ids), len(set(ids)), "duplicate ids")
        self.assertEqual(len(cases), sum(GROUPS.values()))
        self.assertEqual(Counter(c["group"] for c in cases), Counter(GROUPS))
        for c in cases:
            self.assertEqual(c["id"].rsplit("-", 1)[0], c["group"], c["id"])
            if "skipped" in c:
                self.assertTrue(c["skipped"].strip(), c["id"])
                continue
            self.assertRegex(c["brief"], "[ء-ي]", c["id"])

    def test_no_links_or_contact_details(self):
        text = CASES_FILE.read_text(encoding="utf-8") + MODELS_FILE.read_text(encoding="utf-8")
        for pattern in (r"https?:", r"www\.", r"\.(?:com|org|net|sa)\b", r"@\w"):
            self.assertIsNone(re.search(pattern, text), pattern)

    def test_expectations_are_well_formed(self):
        known = set(acs_programs.PROGRAMS)
        metrics = {"stated_plot_m", "level_count", "stated_room_size_m", "stated_room_count",
                   "stated_room_area_m2", "stated_setback_m", "stated_parking_count", "stated_pool_size_m",
                   "stated_dock_count", "stated_clear_height_m", "stated_units_per_level",
                   "stated_space_present", "stated_entrance_side", "stated_capacity"}
        for c in load_cases():
            if "skipped" in c:
                continue
            marks = [c["program"].get("xfail_until"), c.get("dwelling", {}).get("xfail_until")]
            marks += [r.get("xfail_until") for r in c["rows"] + c.get("not_rows", []) + c["unsupported"]]
            for m in marks:
                if m is not None:
                    self.assertRegex(m, MARKER, c["id"])
            spec = c["program"]
            self.assertEqual(len(set(spec) & {"any_of", "none_of"}), 1, c["id"])
            for pid in spec.get("any_of", []) + spec.get("none_of", []):
                self.assertTrue(pid in known or (pid in PLANNED_PROGRAMS and spec.get("xfail_until")),
                                "%s: program %s" % (c["id"], pid))
            if "dwelling" in c:
                self.assertIn(c["dwelling"]["is"], DWELLINGS, c["id"])
            for r in c["rows"] + c.get("not_rows", []):
                self.assertIn(r["metric"], metrics, c["id"])
            for u in c["unsupported"]:
                self.assertTrue(BC.plain(u["words"]) in BC.plain(c["brief"]), "%s: %s" % (c["id"], u["words"]))


class Corpus(unittest.TestCase):
    def test_every_unmarked_expectation_holds(self):
        unexpected = summary()["unexpected"]
        self.assertEqual(unexpected, [], "\n" + "\n".join(unexpected))

    def test_a_marker_that_now_holds_is_removed(self):
        fixed = summary()["fixed"]
        self.assertEqual(fixed, [], "these now hold: remove their xfail_until in cases.jsonl\n" + "\n".join(fixed))


# ── canonical models: the review's codes today ───────────────────────────────
def review_codes(entry):
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(entry["model"], brief=entry["brief"], requirements=BC.extract(entry["brief"]),
                     expected_head=None, note="study corpus")
    review = ws.review(rev.id)
    issues = review.get("issues") or []
    notes = [i for i in issues if i.get("severity") != "error"] + list(review.get("advisories") or [])
    # Of the errors, those the owner is asked about before he approves; the others stop the plan.
    asked = sorted({i.get("code") for i in issues if i.get("ask")})
    return {"can_approve": bool(review.get("can_approve")),
            "errors": sorted({i.get("code") for i in issues if i.get("severity") == "error"}),
            **({"asked": asked} if asked else {}),
            "advisories": sorted({i.get("code") for i in notes}),
            "scopes_not_passed": sorted("%s=%s" % kv for kv in (review.get("scopes") or {}).items() if kv[1] != "PASS")}


def dump_models(doc):
    """models.json text: one line per field of a model entry, so a baseline change
    reads as a one-line diff and a model stays compact."""
    def j(value):
        return json.dumps(value, ensure_ascii=False)
    out = ['{"about": %s,' % j(doc["about"]), ' "models": [']
    for n, entry in enumerate(doc["models"]):
        fields = ",\n   ".join("%s: %s" % (j(k), j(v)) for k, v in entry.items())
        out.append("  {" + fields + "}" + ("," if n < len(doc["models"]) - 1 else ""))
    out.append(" ]}")
    return "\n".join(out) + "\n"


class CanonicalModels(unittest.TestCase):
    def setUp(self):
        self.doc = json.loads(MODELS_FILE.read_text(encoding="utf-8"))

    def test_models_come_from_the_corpus_and_are_valid(self):
        ids = {c["id"] for c in load_cases()}
        groups = Counter()
        for entry in self.doc["models"]:
            self.assertIn(entry["case"], ids)
            groups[entry["case"].rsplit("-", 1)[0]] += 1
            errors = acs_validate.validate_building(entry["model"])[0]
            self.assertEqual(errors, [], entry["case"])
        self.assertEqual(set(groups), set(GROUPS), "a few models per group")

    def test_review_codes_match_the_baseline(self):
        changed = []
        for entry in self.doc["models"]:
            got = review_codes(entry)
            if got != entry["baseline"]:
                changed.append("%s: %s -> %s" % (entry["case"], entry["baseline"], got))
                entry["baseline"] = got
        if UPDATE_BASELINE:
            MODELS_FILE.write_text(dump_models(self.doc), encoding="utf-8")
            print("baseline rewritten: %d changed" % len(changed))
            return
        self.assertEqual(changed, [], "review codes changed; if deliberate, rerun with --update-baseline\n"
                         + "\n".join(changed))


def tearDownModule():
    print_summary()


if __name__ == "__main__":
    unittest.main()
