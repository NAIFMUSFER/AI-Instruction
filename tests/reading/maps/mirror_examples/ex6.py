"""A sketch of the proposed rule on the invented examples: what holds, what asks once, what is only told."""
import copy, json
from unittest.mock import patch
import acs_brief_check as BC, acs_plot_rules as PR, acs_workspace_service as S
import review_plans as RP, facts_buildings as FB
from ex1 import rows_of, look, silent
from ex2 import pool, cellar, CASES as MORE
from ex5 import shifted
from ex3 import typed

HIS = lambda row: row.get("source_id", "brief:text") != "brief:text"        # typed, tabled, his edit, his decision
KEY = lambda row: json.dumps({k: row[k] for k in BC._JUDGED_FIELDS if row.get(k) is not None}, ensure_ascii=False, sort_keys=True)

def sort_out(model, rows, brief, judged=None):
    """(holds, asks, told) of the rows a plan misses. ``judged``: {row key: "right"|"misread"|"unsure"}."""
    holds, asks, told = [], [], []
    for row in BC.rows_for(rows, brief):
        blocking, notes = BC.check(model, [row], brief, absent=False)
        if not blocking: told += [row["metric"]] if notes else []; continue
        said = (judged or {}).get(KEY(row))
        (holds if HIS(row) or said == "right" else told if said == "misread" else asks).append(row["metric"])
    fleet = BC._fleet_check(model, brief)
    if fleet: asks.append("forklifts")
    return holds, asks, told

if __name__ == "__main__":
    print("\n==== ex6 ====\n== p. real misses: every one is asked before approval or holds")
    from ex1 import __dict__ as _  # noqa: F401  (ex1's cases are inside its main)
    for name, model, brief in MORE:
        print("  %-24s %s" % (name, sort_out(model, rows_of("designer", brief), brief)))
    print("== q. one wrong reading of each kind planted on a sound house: by a pattern, then the same value typed by him")
    house, T = RP.house(), "فيلا دورين فيها صالة ومطبخ."
    planted = [{"metric": "stated_plot_m", "expected": 100.0, "sides": [10, 10]}, {"metric": "stated_plot_area_m2", "expected": 90.0},
               {"metric": "stated_room_size_m", "expected": 9.0, "sides": [3, 3], "family": "living", "basis": "clear", "count": 1},
               {"metric": "stated_room_count", "expected": 9, "family": "bedroom"}, {"metric": "stated_parking_count", "expected": 9},
               {"metric": "stated_pool_size_m", "expected": 32.0, "sides": [4, 8]}, {"metric": "stated_dock_count", "expected": 4},
               {"metric": "stated_clear_height_m", "expected": 9.0}, {"metric": "stated_space_present", "expected": 1, "key": "pool"},
               {"metric": "stated_entrance_side", "expected": "S", "side": "S"}, {"metric": "stated_level_max", "expected": 1},
               {"metric": "stated_setback_m", "expected": 9.0, "side": "all"}]
    boxes = 0
    for p in planted:
        out = []
        for src in ("brief:text", "brief:form"):
            row = dict({"id": "brief-x", "label": "بند", "shown": str(p["expected"]), "source": "requested", "source_id": src, "confirmed": True, "evidence": "صالة", "source_span": {"start": 15, "end": 19}}, **p)
            holds, asks, told = [], [], []
            blocking, notes = BC.check(house, [row], T, absent=False)
            if blocking: (holds if HIS(row) else asks).append("yes")
            out.append("stops" if holds else "asked once" if asks else "told" if notes else "passes")
        print("  %-22s today %s | proposed, pattern: %-10s typed: %s" % (p["metric"], "stops" if out[0] == "asked once" else out[0], *out))
    print("== r. his words turned into plot rules (quick generator) still stop with acs_brief_check silent")
    T2 = "فيلا دورين والارتدادات 8 م من كل جهة، والشارع شمال."
    form = [typed("site_width_m", 24, "x"), typed("site_depth_m", 24, "y")]
    try:
        rules = PR.resolve(PR.validate_input({"streets": []}), T2, form, brief_words=True)
        m = PR.stamp(shifted(6, 7, (24, 24)), rules)
        print("  approvable, codes:", look(m, T2, rows_of("quick", T2), True)[1::-1])
    except Exception as e: print("  refused before the start:", type(e).__name__, getattr(e, "code", ""), str(e)[:160])
    print("== s. his written edit is his own word: it holds, whatever the patterns' power")
    T3 = "فيلا دورين فيها غرفتا نوم ومطبخ وصالة."
    before = RP.house(); b, rows, changes = BC.follow_chat_request(before, before, T3, rows_of("designer", T3), "خل عدد غرف النوم 4")
    print("  rows after «خل عدد غرف النوم 4»:", [(r["metric"], r.get("expected"), r.get("source_id")) for r in rows if r["metric"] == "stated_room_count"], "| told:", changes)
    print("  sorted:", sort_out(before, rows, b))
