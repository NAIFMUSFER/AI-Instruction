# What the two new presses meet on the server today.
import inspect, acs_brief_check as BC, acs_agent_designer as D, acs_designer_workspace as W, acs_workspace_service as S
brief="فيلا دورين فيها مجلس وصالة، وبيت أهلي فيه 7 غرف نوم وما كفّتنا"
rows=D.requirements_for(None,[],brief)
name=lambda rs:[(r["metric"],r.get("family") or '',r.get("expected"),r.get("source_id"),r.get("id")) for r in rs]
print("read:",name(rows))
kept=[r for r in rows if r["metric"]!="stated_room_count"]
print("row simply removed, then current_rows:",name(BC.current_rows(kept,brief)))
print("row simply removed, then requirements_for (a later design):",name(D.requirements_for(None,kept,brief)))
row=next(r for r in rows if r["metric"]=="stated_room_count")
for sid in ("brief:text","brief:form","review:owner",None):
    r={k:v for k,v in row.items() if k!="source_id"}
    if sid: r["source_id"]=sid
    print("judge may excuse a row marked",sid,":",BC.judged_key(r) is not None,"| kept by current_rows as:",[(x.get("source_id"),x.get("expected")) for x in BC.current_rows([r],brief) if x["metric"]=="stated_room_count"])
print("metrics the judge may excuse:",sorted(BC._READ_METRICS))
print("metrics with an accept press:",sorted(BC.ACCEPTABLE),"+",sorted(S.DESIGNED_METRICS))
stated=[m for m in BC.METRICS if m not in BC.ACCEPTABLE]
print("stated metrics with NO accept press:",sorted(stated))
print("page row for a table line on the server:", W.STATED_METRICS)
for bad in ([{"id":"x","metric":"stated_room_count","family":"bedroom","expected":4,"source":"requested","source_id":"brief:form","confirmed":True,"evidence":"4"}],):
    try: print(W.stated_requirements(bad,"x"))
    except Exception as e: print("a brief:form row of another metric in action design:",getattr(e,"code",""),e)
