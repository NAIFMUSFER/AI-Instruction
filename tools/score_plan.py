"""Score stored plans for the generation tests (FB-03, success criteria M01-M07).

    python3 tools/score_plan.py PLAN.json [--brief-file B.txt] [--job JOB.json ...] [--type villa] [--id V03]
    python3 tools/score_plan.py --manifest RUN.json        # several plans, summed per building type

PLAN.json is a stored plan: a revision document (``revision_json`` or its content:
``model``, ``requirements``, ``brief``), a test fixture (``building`` or ``model``,
``brief``, ``requirements``) or a bare model. The brief comes from the file or
``--brief``/``--brief-file``; with no stored requirements the brief is read again
(acs_brief_check.extract). A job record is the acs_workspace_jobs row as JSON; give
the first job first and a resumed one after it.

The manifest is a list of entries ``{"id", "type", "plan", "brief", "brief_file",
"jobs"}``; relative paths are read from the manifest's folder.

What is printed (JSON, the same bytes on every run):

- requirement_match: each row the brief states (rooms, counts, sizes, plot …) as the
  review compares it (acs_brief_check.check): matched, asked (a proposed size shown
  for the owner's yes), mismatched or noted. The M03 meaning sheet is filled by the
  scorer; this is its automatic part.
- clear_size (M04): each stated room size against the drawn clear size between the
  finished inside faces of the walls (acs_room_dimensions), ±0.05 m either way round;
  exact share and exact-or-asked share.
- notes (M05/M06): blocking and advisory notes of the canonical review
  (acs_plan_review.PlanWorkspace with acs_plan_bridge.existing_geometry_verifier),
  counted as the page counts them: an issue is blocking unless its severity is
  "advisory", or the review asks the owner about it before he approves («asked»: a
  difference from his words). A version with either is not a clean first attempt.
- space: measures that can be computed from the model for the scorecard's space
  items (E8, D2, real use of area). They are proxies: M07 itself is scored by the
  scorecard, and no threshold is applied here.
- jobs (M01/M02, M11/M12): first-attempt and after-repair outcome from the job
  records, with the AI repair requests, cost and phase times stored by FB-03
  (progress.measure). A job stored before FB-03 has no measure: "not recorded".

Offline and free: no provider, no network, no database.
"""
from __future__ import annotations

import argparse
from collections import Counter
from datetime import datetime
import json
import math
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

import acs_brief_check as BC  # noqa: E402
import acs_room_dimensions as RD  # noqa: E402
from acs_dwelling_zoning import CIRCULATION_ROLES, HABITABLE_ROLES  # noqa: E402
from acs_geometry_contract import core_room  # noqa: E402

TYPES = ("villa", "apartment", "warehouse", "office", "hotel", "unusual", "conflicting", "other")
# Brief ids of the test matrix: V03 is a villa, X01 a conflicting brief.
PREFIX = {"V": "villa", "A": "apartment", "W": "warehouse", "C": "office", "H": "hotel",
          "U": "unusual", "X": "conflicting"}
# The model's own type (acs_programs.json ids) when no brief id or type is given.
MODEL_TYPES = {"villa": "villa", "apartment": "apartment", "warehouse": "warehouse", "industrial": "warehouse",
               "factory": "warehouse", "logistics": "warehouse", "auto_workshop": "warehouse",
               "office": "office", "commercial": "office", "retail": "office", "restaurant": "office",
               "hotel": "hotel", "istiraha": "hotel"}
BEDROOMS = frozenset(BC.FAMILIES["bedroom"][0])
_ARABIC = re.compile(r"[؀-ۿ]")
# Review codes that say a row could not be measured yet, not that the design differs.
UNMEASURED = {"REQUIREMENT_NOT_MEASURABLE"}


def _num(v):
    return type(v) in (int, float) and math.isfinite(v)


def _r(v, n=3):
    return round(float(v), n)


# ── input ────────────────────────────────────────────────────────────────────
def load_plan(doc, brief=None):
    """(model, requirements, brief) of a stored plan document."""
    if isinstance(doc, dict) and isinstance(doc.get("revision_json"), dict):
        doc = doc["revision_json"]
    if not isinstance(doc, dict):
        raise ValueError("a plan is a JSON object")
    model = next((doc[k] for k in ("model", "building") if isinstance(doc.get(k), dict)), None)
    if model is None and isinstance(doc.get("floors"), dict):
        model = doc
    if model is None:
        raise ValueError("no model in the plan file")
    if brief is None:
        brief = doc.get("brief") if isinstance(doc.get("brief"), str) else ""
    requirements = doc.get("requirements") if isinstance(doc.get("requirements"), list) else None
    if requirements is None:
        requirements = BC.extract(brief)
    return model, requirements, brief


def building_type(model, brief, requirements, given=None, brief_id=None):
    """One of TYPES: the given type, the test matrix's brief id, else the model's own type."""
    if given:
        if given not in TYPES:
            raise ValueError("unknown building type %r (one of %s)" % (given, ", ".join(TYPES)))
        return given
    if isinstance(brief_id, str) and brief_id[:1].upper() in PREFIX:
        return PREFIX[brief_id[:1].upper()]
    meta = model.get("meta") if isinstance(model.get("meta"), dict) else {}
    kind = str(meta.get("type") or "").strip().lower()
    if kind in MODEL_TYPES:
        return MODEL_TYPES[kind]
    if kind in ("", "residential", "house", "dwelling"):
        from acs_residential_access import APARTMENTS, NON_DWELLING, dwelling_kind
        found = dwelling_kind(model, brief, requirements)
        return "apartment" if found == APARTMENTS else ("other" if found == NON_DWELLING else "villa")
    return "other"


# ── the canonical review ─────────────────────────────────────────────────────
def review(model, requirements, brief):
    """The review the product gives a saved version: (summary, its notes). A note is
    blocking unless its severity is "advisory" or the review only asks about it (``ask``)."""
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanError, PlanWorkspace
    ws = PlanWorkspace(existing_geometry_verifier)
    try:
        rev = ws.propose(model, brief=brief, requirements=requirements, expected_head=None, note="score")
        got = ws.review(rev.id)
    except PlanError as exc:
        return {"error": exc.code}, None
    issues = [i for i in got.get("issues") or [] if isinstance(i, dict)]
    asked = [i for i in issues if i.get("severity") != "advisory" and i.get("ask")]
    blocking = [i for i in issues if i.get("severity") != "advisory" and not i.get("ask")]
    advisory = [i for i in issues if i.get("severity") == "advisory"] + \
        [i for i in got.get("advisories") or [] if isinstance(i, dict)]
    texts = [i.get("message") for i in advisory if isinstance(i.get("message"), str) and i["message"].strip()]
    summary = {"can_approve": bool(got.get("can_approve")),
               "blocking": len(blocking),
               "blocking_codes": dict(sorted(Counter(str(i.get("code")) for i in blocking).items())),
               "asked": len(asked),
               "asked_codes": dict(sorted(Counter(str(i.get("code")) for i in asked).items())),
               "advisory": len(advisory),
               "advisory_codes": dict(sorted(Counter(str(i.get("code")) for i in advisory).items())),
               "advisory_in_arabic": sum(1 for t in texts if _ARABIC.search(t)),
               "advisory_with_text": len(texts)}
    return summary, {"blocking": blocking + asked, "advisory": advisory}


# ── M03: the brief's rows as the review compares them ────────────────────────
def requirement_match(model, requirements, brief, notes=None):
    """Each row the owner's brief and form state, as the review holds it: the
    program rows (storeys, plot, rooms by kind …) from the review's notes, the
    brief's numbers from acs_brief_check.check (run here even when a geometry
    finding kept the review from comparing them)."""
    rows, seen = [], set()
    for row in list(requirements) + BC.rows_for(requirements, brief):
        rid = row.get("id") if isinstance(row, dict) else None
        if rid is None or rid in seen or row.get("metric") == BC.NONE_STATED:
            continue
        seen.add(rid)
        rows.append(row)
    blocking, advisory = BC.check(model, requirements, brief)
    if notes is not None:
        blocking, advisory = blocking + notes["blocking"], advisory + notes["advisory"]
    codes = {}
    for level, found in (("blocking", blocking), ("advisory", advisory)):
        for item in found:
            if item.get("requirement_id") is not None:
                codes.setdefault(item["requirement_id"], {}).setdefault(level, set()).add(str(item.get("code")))
    out, states = [], Counter()
    for row in rows:
        rid, found = row.get("id"), codes.get(row.get("id"), {})
        if found.get("blocking") and found["blocking"] <= UNMEASURED:
            state = "not_measurable"       # e.g. en-suite bedrooms before the doors are drawn
        elif found.get("blocking"):
            state = "asked" if isinstance(row.get("proposed"), list) else "mismatched"
        elif found.get("advisory"):
            state = "noted"
        elif notes is None and row.get("metric") not in BC.METRICS:
            state = "not_reviewed"         # the review refused the plan: its program rows were not compared
        else:
            state = "matched"
        states[state] += 1
        out.append({"id": rid, "metric": row.get("metric"), "role": row.get("role"), "label": row.get("label"),
                    "expected": row.get("expected"), "state": state,
                    "codes": sorted(found.get("blocking", set()) | found.get("advisory", set()))})
    total = len(rows)
    return {"rows": total, "matched": states["matched"], "asked": states["asked"],
            "mismatched": states["mismatched"], "noted": states["noted"],
            "not_measurable": states["not_measurable"], "not_reviewed": states["not_reviewed"],
            "share": _r((states["matched"] + states["asked"]) / total) if total else None,
            "items": out}


# ── M04: stated clear sizes against the drawn ones ───────────────────────────
def clear_size(model, requirements, brief):
    rows = RD.size_rows(requirements, brief)
    items = []
    for row, rooms in RD.size_targets(model, rows):
        basis = row.get("basis") if row.get("basis") in RD.BASES else RD.CLEAR
        count = row.get("count") if type(row.get("count")) is int and row["count"] > 0 else 1
        drawn = []
        for template, room in rooms:
            size = RD.oriented(row["sides"], BC._size(room, model, basis))
            drawn.append({"floor": template, "room": room.get("id"), "name": room.get("name"),
                          "size": [_r(size[0], 2), _r(size[1], 2)],
                          "diff": [_r(size[0] - row["sides"][0], 2), _r(size[1] - row["sides"][1], 2)],
                          "within": RD.matches(row["sides"], size)})
        exact = len(drawn) >= count and all(d["within"] for d in drawn)
        # The owner was shown a proposed size and asked (or already said yes to one).
        asked = isinstance(row.get("proposed"), list) or bool(BC.size_pairs(row.get("accepted")))
        items.append({"id": row.get("id"), "label": row.get("label"), "stated": row["sides"], "basis": basis,
                      "count": count, "rooms": drawn, "exact": exact, "asked": asked,
                      "exact_or_asked": exact or asked})
    total = len(items)
    return {"rows": total, "tolerance_m": RD.TOLERANCE_M,
            "exact": sum(1 for i in items if i["exact"]),
            "exact_or_asked": sum(1 for i in items if i["exact_or_asked"]),
            "exact_share": _r(sum(1 for i in items if i["exact"]) / total) if total else None,
            "exact_or_asked_share": _r(sum(1 for i in items if i["exact_or_asked"]) / total) if total else None,
            "items": items}


# ── M07 proxies: what the model itself measures ──────────────────────────────
def _role(room):
    return str(room.get("role") or "").strip().lower()


def space(model):
    """Drawn areas (rectangles on wall centrelines) and clear proportions, per occupied storey."""
    try:
        sizes = RD.clear_sizes(model)
    except Exception:
        sizes = {}
    levels = BC._levels_of(model)
    enclosed = circulation = covered = 0.0
    habitable, spreads = [], []
    for index, template in levels:
        rooms = [r for t, r in BC._rooms(model, index) if _role(r) not in BC.OUTDOOR_ROLES]
        if not rooms:
            continue
        rects = [BC._rect(r) for r in rooms]
        x0, z0 = min(x for x, _, _, _ in rects), min(z for _, z, _, _ in rects)
        x1, z1 = max(x + w for x, _, w, _ in rects), max(z + d for _, z, _, d in rects)
        covered += (x1 - x0) * (z1 - z0)
        units = Counter()
        for room, (_, _, w, d) in zip(rooms, rects):
            enclosed += w * d
            if core_room(room) or _role(room) in CIRCULATION_ROLES:
                circulation += w * d
            if isinstance(room.get("unit_id"), str) and room["unit_id"].strip():
                units[room["unit_id"]] += w * d
            if _role(room) in HABITABLE_ROLES | BEDROOMS:
                cw, cd = sizes.get((template, room.get("id")), (w, d))
                if cw > 0 and cd > 0:
                    habitable.append((max(cw, cd) / min(cw, cd), min(cw, cd), index, room))
        if len(units) >= 2:
            big, small = max(units.values()), min(units.values())
            spreads.append(100.0 * (big - small) / big if big > 0 else 0.0)

    def named(item):
        return {"storey": item[2], "room": item[3].get("id"), "name": item[3].get("name")}
    worst = max(habitable, key=lambda h: (h[0], -h[2])) if habitable else None
    narrow = min(habitable, key=lambda h: (h[1], h[2])) if habitable else None
    return {"storeys": len(levels), "enclosed_m2": _r(enclosed, 2),
            "area_use": _r(enclosed / covered) if covered else None,
            "circulation_share": _r(circulation / enclosed) if enclosed else None,
            "habitable_rooms": len(habitable),
            "longest_proportion": dict(named(worst), ratio=_r(worst[0], 2)) if worst else None,
            "narrowest_room": dict(named(narrow), clear_short_side_m=_r(narrow[1], 2)) if narrow else None,
            # The scorecard's E8 anchor for apartments: flats unequal by more than 5%.
            "flat_area_spread_pct": _r(max(spreads), 1) if spreads else None,
            "note": "proxies for the scorecard; M07 is scored by the scorecard"}


# ── M01/M02 and the job's own measure ────────────────────────────────────────
def _when(text):
    try:
        return datetime.fromisoformat(str(text).replace("Z", "+00:00"))
    except ValueError:
        return None


def _job_measure(job):
    progress = job.get("progress") if isinstance(job.get("progress"), dict) else {}
    measure = progress.get("measure") if isinstance(progress.get("measure"), dict) else None
    if measure is None:
        return None
    phases = {}
    for item in measure.get("phases") or []:
        if not isinstance(item, dict):
            continue
        start, end = _when(item.get("start")), _when(item.get("end"))
        try:
            seconds = (end - start).total_seconds()
        except TypeError:                    # a time missing, or one without its zone
            continue
        phases[str(item.get("phase"))] = _r(phases.get(str(item.get("phase")), 0) + seconds, 2)
    kinds = measure.get("kinds") if isinstance(measure.get("kinds"), dict) else {}
    repair = kinds.get("repair") if isinstance(kinds.get("repair"), dict) else {}
    unpriced = measure.get("unpriced_requests")
    unpriced = unpriced if type(unpriced) is int and unpriced >= 0 else 0
    return {"requests": measure.get("requests"), "cost_usd": measure.get("cost_usd"),
            "unpriced_requests": unpriced,
            # A job some of whose requests had no price has a cost that is not whole.
            "cost_complete": _num(measure.get("cost_usd")) and not unpriced,
            "price_basis": measure.get("price_basis"), "phase_seconds": phases,
            "ai_repair_requests": repair.get("requests", 0)}


def _resumed(job):
    command = job.get("resume_command") if isinstance(job.get("resume_command"), dict) else {}
    return bool(command.get("resume_job_id"))


def jobs_outcome(jobs, blocking):
    """M01/M02 from the job records (first job first) and how many notes the scored version blocks on or asks about.
    The hard-gate sheet and the type rubric are the scorer's; this is the automatic part."""
    jobs = [j.get("job") if isinstance(j.get("job"), dict) else j for j in jobs if isinstance(j, dict)]
    if not jobs:
        return None
    first, final = jobs[0], jobs[-1]
    clean = isinstance(blocking, int) and blocking == 0
    measures = [_job_measure(j) for j in jobs]
    recorded = all(m is not None for m in measures)
    return {"jobs": len(jobs), "resumes": sum(1 for j in jobs if _resumed(j)),
            "first_state": first.get("state"), "final_state": final.get("state"),
            "first_attempt_success": (len(jobs) == 1 and not _resumed(first) and first.get("state") == "SUCCEEDED"
                                      and bool(first.get("revision_id")) and clean),
            "after_repair_success": (final.get("state") == "SUCCEEDED" and bool(final.get("revision_id")) and clean
                                     and sum(1 for j in jobs if _resumed(j)) <= 1),
            # FB-15: jobs that saved a draft their own review blocks («needs repair»):
            # stored FAILED, so never a success above; counted apart here.
            "needs_repair": sum(1 for j in jobs if j.get("state") == "FAILED"
                                and j.get("error_code") == "PLAN_NEEDS_REPAIR"),
            "ai_repair_requests": sum(m["ai_repair_requests"] for m in measures) if recorded else "not recorded",
            # The cost only when every job's cost is whole; otherwise it is "not
            # fully recorded" (a job not measured, or a request with no price).
            "cost_usd": (_r(sum(m["cost_usd"] for m in measures), 6)
                         if recorded and all(m["cost_complete"] for m in measures) else None),
            "cost_recorded": ("full" if recorded and all(m["cost_complete"] for m in measures)
                              else "not fully recorded"),
            "unpriced_requests": sum(m["unpriced_requests"] for m in measures) if recorded else "not recorded",
            "per_job": [m if m is not None else "not recorded" for m in measures]}


# ── one plan, many plans ─────────────────────────────────────────────────────
def score(doc, brief=None, jobs=(), given_type=None, brief_id=None):
    model, requirements, brief = load_plan(doc, brief)
    out = {"id": brief_id, "type": building_type(model, brief, requirements, given_type, brief_id)}
    out["notes"], notes = review(model, requirements, brief)
    out["requirement_match"] = requirement_match(model, requirements, brief, notes)
    out["clear_size"] = clear_size(model, requirements, brief)
    out["space"] = space(model)
    stops = out["notes"].get("blocking")
    out["jobs"] = jobs_outcome(list(jobs), None if stops is None else stops + out["notes"]["asked"])
    return out


def _mean(values):
    values = [v for v in values if _num(v)]
    return _r(sum(values) / len(values)) if values else None


def by_type(scores):
    """Per building type: the means and shares the success criteria report."""
    out = {}
    for kind in TYPES:
        group = [s for s in scores if s["type"] == kind]
        if not group:
            continue
        sized = [i for s in group for i in s["clear_size"]["items"]]
        timed = [s["jobs"] for s in group if s["jobs"]]
        out[kind] = {
            "plans": len(group),
            "requirement_match_mean": _mean(s["requirement_match"]["share"] for s in group),
            "clear_size_rows": len(sized),
            "clear_size_exact_share": _r(sum(i["exact"] for i in sized) / len(sized)) if sized else None,
            "clear_size_exact_or_asked_share":
                _r(sum(i["exact_or_asked"] for i in sized) / len(sized)) if sized else None,
            "blocking_mean": _mean(s["notes"].get("blocking") for s in group),
            "asked_mean": _mean(s["notes"].get("asked") for s in group),
            "advisory_mean": _mean(s["notes"].get("advisory") for s in group),
            "first_attempt_success": "%d of %d" % (sum(j["first_attempt_success"] for j in timed), len(timed))
            if timed else None,
            "after_repair_success": "%d of %d" % (sum(j["after_repair_success"] for j in timed), len(timed))
            if timed else None,
            "needs_repair": "%d of %d" % (sum(1 for j in timed if j.get("needs_repair")), len(timed))
            if timed else None,
            # Means over the plans whose cost is whole; the others are counted apart.
            "cost_usd_mean": _mean(j["cost_usd"] for j in timed if j["cost_recorded"] == "full"),
            "cost_plans": sum(1 for j in timed if j["cost_recorded"] == "full"),
            "cost_not_fully_recorded": sum(1 for j in timed if j["cost_recorded"] != "full"),
        }
    return out


def _read(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def run_manifest(path):
    base = Path(path).resolve().parent
    entries = _read(path)
    if not isinstance(entries, list):
        raise ValueError("a manifest is a list of plans")
    scores = []
    for entry in entries:
        brief = entry.get("brief")
        if entry.get("brief_file"):
            brief = (base / entry["brief_file"]).read_text(encoding="utf-8")
        jobs = [_read(base / j) for j in entry.get("jobs") or []]
        scores.append(score(_read(base / entry["plan"]), brief, jobs, entry.get("type"), entry.get("id")))
    return {"plans": scores, "by_type": by_type(scores)}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    parser.add_argument("plan", nargs="?", help="a stored plan JSON file")
    parser.add_argument("--manifest", help="a JSON list of plans to score together")
    parser.add_argument("--brief", help="the brief text")
    parser.add_argument("--brief-file", help="a file holding the brief text")
    parser.add_argument("--job", action="append", default=[], help="a job record JSON (first job first)")
    parser.add_argument("--type", choices=TYPES, help="the building type, when the brief id does not give it")
    parser.add_argument("--id", help="the test matrix's brief id (V03, A08 …)")
    args = parser.parse_args(argv)
    if args.manifest:
        result = run_manifest(args.manifest)
    elif args.plan:
        brief = Path(args.brief_file).read_text(encoding="utf-8") if args.brief_file else args.brief
        one = score(_read(args.plan), brief, [_read(j) for j in args.job], args.type, args.id)
        result = {"plans": [one], "by_type": by_type([one])}
    else:
        parser.error("give a plan file or --manifest")
    print(json.dumps(result, ensure_ascii=False, indent=1, sort_keys=True))
    return 0


if __name__ == "__main__":
    sys.exit(main())
