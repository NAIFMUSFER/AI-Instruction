# Invented descriptions: which rows and refusals the server reads from each. Read only.
import json, sys
import acs_brief_check as BC, acs_plot_rules as PR, acs_type_scopes as TS, acs_programs as P
import acs_designer_workspace as DW, acs_agent_designer as D
T = [l.rstrip("\n") for l in open(sys.argv[1], encoding="utf-8") if l.strip()]
for i, t in enumerate(T, 1):
    t = t.replace("\\n", "\n")
    print("==", i, t)
    for r in D.requirements_for(None, [], t):
        print("   row", r["metric"], "|", r.get("label"), "|", r.get("shown"), "|", r.get("key") or r.get("side") or r.get("family") or "", "| «%s»" % r.get("evidence"))
    doubts = []
    try: DW.held_rows({"action": "design_rows", "brief": t, "as_written": True}, doubts)
    except Exception as e: print("   HELD", getattr(e, "code", e), str(e)[:200])
    for c, m in doubts: print("   DOUBT", c, m[:260])
    s = PR.brief_streets(t)
    print("   streets", s, "setbacks", PR.stated_setbacks(t, s[0][0] if s[0] else None), "dwelling", PR.dwelling(t, []), "type", P.read_type(t)["type"])
