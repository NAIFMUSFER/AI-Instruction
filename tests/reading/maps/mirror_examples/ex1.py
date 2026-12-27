"""What blocks a design that really misses something he asked for: today, and once a pattern
alone may not block (emulated: acs_brief_check.check hands its findings over as notes).
Every text here is invented. No request, no network."""
import copy, json, sys
from unittest.mock import patch
import acs_agent_designer as D
import acs_brief_check as BC
import acs_workspace_service as S
from acs_plan_bridge import existing_geometry_verifier
from acs_plan_review import PlanWorkspace
import review_plans as RP

real_check = BC.check
def silent(*a, **k):
    blocking, advisory = real_check(*a, **k)
    return [], list(advisory) + [dict(b) for b in blocking]

def rows_of(path, brief, typed=()):
    typed = [dict(r) for r in typed]
    if path == "designer":
        return D.requirements_for(None, typed, brief)
    cmd = {"brief": brief, "requirements": typed, "action": "generate"}
    if path == "upload":
        cmd["source_id"] = "00000000-0000-4000-8000-000000000001"
    return S.stated_rows(cmd)

def look(model, brief, rows, off):
    ws = PlanWorkspace(existing_geometry_verifier)
    rows = rows or BC.none_stated(brief)
    rev = ws.propose(copy.deepcopy(model), brief=brief, requirements=rows, expected_head=None, note="x")
    if off:
        with patch.object(BC, "check", silent):
            rep = ws.review(rev.id)
    else:
        rep = ws.review(rev.id)
    return [(i.get("code"), i.get("requirement_id")) for i in rep["issues"]], rep["can_approve"], rep, rev

if __name__ == "__main__":
    house = RP.house()
    CASES = [
      ("plot_m", house, "بيت دورين على قطعة طولها 30 م وعرضها 20 م، فيه صالة ومطبخ وغرفتا نوم."),
      ("plot_area", house, "بيت دورين على أرض مساحتها 900 متر مربع، فيه صالة ومطبخ وغرفتا نوم."),
      ("room_size", house, "بيت دورين. الصالة 6 × 8 م، والمطبخ جنبها."),
      ("room_count", house, "بيت دورين فيه خمس غرف نوم ومطبخ."),
      ("room_area", house, "بيت دورين. مساحة المطبخ 30 متر مربع."),
      ("setback", house, "بيت دورين. ارتداد من كل الجهات 6 م."),
      ("parking", house, "بيت دورين وأمامه مواقف لثلاث سيارات."),
      ("pool_size", house, "بيت دورين ومعه مسبح 4 × 8 م."),
      ("clear_height", house, "بيت دورين. الارتفاع الصافي للدور الأرضي 5 م."),
      ("units_per_level", RP.flats(), "عمارة دورين، في كل دور ثلاث شقق."),
      ("space_present", house, "بيت دورين فيه صالة ومطبخ ومجلس للضيوف وغرفة سائق."),
      ("space_absent", RP.with_basement(RP.house()), "بيت دورين بدون قبو، فيه صالة ومطبخ."),
      ("space_absent (room)", house, "بيت بدون مطبخ، فيه صالة وغرفتا نوم."),
      ("level_max", house, "بيت بدون دور ثاني، فيه صالة ومطبخ وغرفتا نوم."),
      ("level_count (read)", house, "بيت من ثلاثة أدوار فيه صالة ومطبخ."),
      ("entrance_side", house, "بيت دورين، المدخل من الجنوب."),
      ("unsupported", house, "بيت دورين سقفه قبة كبيرة."),
      ("shape", house, "بيت دورين فيه صالة بواجهة نصف دائرية."),
      ("capacity", house, "بيت دورين والصالة تتسع 40 شخصًا."),
    ]
    for name, model, brief in CASES:
        print("\n##", name, "|", brief)
        for path in ("designer", "quick", "upload"):
            try:
                rows = rows_of(path, brief)
            except Exception as e:
                print("  %-9s rows refused: %s %s" % (path, type(e).__name__, getattr(e, "code", ""))); continue
            read = [(r["metric"], r.get("expected"), r.get("source_id")) for r in rows if r.get("metric") != "stated_none"]
            now, ok, rep, _ = look(model, brief, rows, False)
            then, ok2, _, _ = look(model, brief, rows, True)
            notes = [a["message"][:90] for a in rep["advisories"] if a.get("requirement_id")]
            print("  %-9s read %s\n            today  approve=%s %s\n            step1  approve=%s %s  notes=%s" % (path, read, ok, now, ok2, then, notes))
