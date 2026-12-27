"""What ex1 and ex2 did not show stopping: a storey limit, a room's area, forklifts, a storey he counted."""
import review_plans as RP, facts_buildings as FB
from ex1 import rows_of, look
from ex2 import three
print("\n==== ex7 ====")
for name, model, brief in [("storey limit", three(), "فيلا بدون دور ثاني، فيها صالة ومطبخ."), ("room area", RP.house(), "المطبخ 30 م²، والبيت دورين."),
                           ("room area 2", RP.house(), "فيلا دورين. المطبخ مساحته 30 م²."), ("forklifts", FB.warehouse(), "مستودع تعمل فيه 6 رافعات شوكية."),
                           ("storeys counted", three(), "فيلا من دورين فقط، فيها صالة ومطبخ.")]:
    for path in ("designer", "quick", "upload"):
        rows = rows_of(path, brief)
        now, ok, rep, _ = look(model, brief, rows, False); then, ok2, _, _ = look(model, brief, rows, True)
        print("  %-16s %-8s read %s\n      today %s %s | silent %s %s told %s" % (name, path, [(r["metric"], r.get("expected")) for r in rows if r["metric"] != "stated_none"], ok, now, ok2, then,
              [a["code"] for a in rep["advisories"] if "UNASKED" in str(a.get("code"))]))
