"""Second set: the wordings ex1 did not catch, buildings with the thing drawn, a warehouse, typed values."""
import copy, json
import acs_brief_check as BC, acs_workspace_service as S
import review_plans as RP
from ex1 import rows_of, look

def pool(m):
    m = copy.deepcopy(m); m["site"]["features"] = [{"id": "p", "kind": "pool", "name": "مسبح", "rect": [14, 4, 4, 8]}]; return m
def three():
    m = RP.house(); m["floors"]["top"] = copy.deepcopy(m["floors"]["upper"])
    for r in m["floors"]["top"]["rooms"]: r["id"] += "_t"
    m["levels"].append({"id": "L2", "index": 2, "template": "top", "elevation": 6.4, "height": 3.2, "name": "الدور الثاني"}); return m
def cellar():
    return RP.with_basement(RP.house(),
        RP.room("store", "storage", [0, 0, 5, 9], RP.door("E", 6), name="مخزن القبو"),
        RP.room("stair_b", "stairs", [5, 4, 3, 5], RP.door("W", 2), name="الدرج", core_id="s1"))

CASES = [
  ("plot_m", RP.house(), "فيلا دورين على أرض 20 × 30 م، فيها صالة ومطبخ."),
  ("setback", RP.house(), "فيلا دورين، الارتداد الأمامي 6 م والجانبي 3 م."),
  ("setback", RP.house(), "فيلا دورين والارتدادات 5 م من كل جهة."),
  ("clear height", RP.house(), "فيلا دورين بارتفاع صافي 5 م لكل دور."),
  ("room area", RP.house(), "فيلا دورين، صالة مساحتها 80 م²."),
  ("room area", RP.house(), "فيلا دورين فيها مطبخ 30 م²."),
  ("pool ruled out", pool(RP.house()), "فيلا دورين بدون مسبح، فيها صالة ومطبخ."),
  ("basement ruled out", cellar(), "فيلا دورين بدون قبو، فيها صالة ومطبخ."),
  ("basement not named", cellar(), "فيلا دورين فيها صالة ومطبخ."),
  ("majlis ruled out", RP.house(), "فيلا دورين مابي صالة، فيها مطبخ."),
  ("third storey ruled out", three(), "فيلا بدون دور ثالث، فيها صالة ومطبخ."),
  ("storeys read", three(), "فيلا دورين فيها صالة ومطبخ."),
  ("bathrooms", RP.house(), "فيلا دورين فيها أربع حمامات."),
  ("ensuite", RP.house(), "فيلا دورين، كل غرفة نوم بحمامها الخاص."),
]
if __name__ == "__main__":
    for name, model, brief in CASES:
        print("\n##", name, "|", brief)
        for path in ("designer", "quick", "upload"):
            rows = rows_of(path, brief)
            read = [(r["metric"], r.get("key") or r.get("family") or "", r.get("expected")) for r in rows if r.get("metric") not in ("stated_none", "level_count")]
            lv = [(r.get("expected"), r.get("source_id")) for r in rows if r.get("metric") == "level_count"]
            now, ok, rep, _ = look(model, brief, rows, False)
            then, ok2, _, _ = look(model, brief, rows, True)
            print("  %-9s read %s levels %s\n            today  approve=%s %s\n            step1  approve=%s %s" % (path, read, lv, ok, now, ok2, then))
