"""P7: (a) a finding the AI judge calls «misread»: which sources it can settle. (b) front setback: where the side of the
street comes from, the text or the plan. (c) which reads of the TEXT still run in a version whose rows are all brief:read."""
import os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from tiny import *
import acs_brief_check as B
import acs_plan_review as R
import acs_brief_judge as J

BRIEF = "مبنى مكاتب من دورين، فيه 5 غرف نوم."
span = lambda w: {"evidence": w, "source_span": {"start": BRIEF.index(w), "end": BRIEF.index(w) + len(w)}}
model = plan([GROUND, FIRST], {"g": beds(1), "u": beds(3)}, kind="office")


def one(source, **kw):
    return dict(row("stated_room_count", 5, id="r1", family="bedroom", label="غرف النوم", source_id=source), **span("5 غرف نوم"), **kw)


print("== (a) the judge says misread")
for name, patch in (("as built", False), ("from_words knows brief:read", True)):
    real = B.from_words
    if patch:
        B.from_words = lambda r: real(r) or r.get("source_id") == "brief:read"
    for s in ("brief:text", "brief:read"):
        r1 = one(s)
        issues, _ = B.check(model, [r1], BRIEF, absent=False)
        key = B.finding_key(r1, issues[0])
        judged = copy.deepcopy(model)
        judged["meta"][B.JUDGED_KEY] = {"version": 2, "misread": [{"key": key, "id": "r1", "said": issues[0]["message"], "why": "المقصود خمس غرف مكاتب"}], "right": [], "demands": []}
        after, notes = B.check(judged, [r1], BRIEF, absent=False)
        print("%-28s %-11s before: %s; after: blocking=%s notes=%s" % (name, s, "asked" if issues[0].get("ask") else "HOLDS", [("asked" if i.get("ask") else "HOLDS") for i in after], len(notes)))
    B.from_words = real

print("\n== (b) setback front 6 m, building 3 m from S and 20 m from N; the side of the street")
m = plan([GROUND], {"g": beds(2)}, site=(30, 30), at=(3, 22.6))
front = row("stated_setback_m", 6, side="front", label="الارتداد الأمامي", shown="6 م")
for title, brief, site in (("nothing known", "ارتداد أمامي 6 م", None), ("text: شارع جنوبي", "شارع جنوبي، ارتداد أمامي 6 م", None),
                           ("text: شارع شمالي", "شارع شمالي، ارتداد أمامي 6 م", None), ("plan: site.street_sides S", "ارتداد أمامي 6 م", ["S"]),
                           ("text N, plan S", "شارع شمالي، ارتداد أمامي 6 م", ["S"])):
    x = copy.deepcopy(m)
    if site:
        x["site"]["street_sides"] = site
    print(title, "->", end=" ")
    say("front 6", x, front, brief)

print("\n== (c) text readers that still run when the only row is the reading's")
for title, brief in (("forklifts", "مستودع فيه 3 رافعات شوكية."), ("ruled-out basement", "فيلا دورين بدون قبو."), ("cap", "فيلا بدون دور ثالث."),
                     ("unclear", "فيلا 4 أدوار، بدون دور ثالث."), ("two meanings", "فيلا فيها 5 غرف نوم و3 غرف نوم في الملحق.")):
    r1 = dict(row("stated_none", 0, id="read-none", source_id="brief:read"), evidence=brief)
    b, a = B.check(plan([BASEMENT, GROUND, FIRST, SECOND], {"b": beds(1), "g": beds(1), "u": beds(2)}), [r1], brief)
    print("%-20s blocking=%s notes=%s" % (title, [(i["code"], i["requirement_id"], "asked" if i.get("ask") else "HOLDS") for i in b],
                                          [(i["code"], i["requirement_id"], i["message"][:60]) for i in a]))
