import json, acs_plan_review as R, acs_brief_check as BC, acs_workspace_service as S, acs_agent_designer as D
c={x["name"]:x for x in json.load(open('/home/user/wt/tmp/map_bodies.json'))}
room=lambda i,n,x,z,w,d,role:{"id":i,"name":n,"role":role,"rect":[x,z,w,d]}
def model(levels,W,H):
    t={"T%d"%i:{"rooms":[room("r1","صالة",2,2,6,5,"living"),room("r2","مجلس",8,2,6,5,"majlis")]} for i in range(levels)}
    return {"site":{"w":W,"d":H},"defaults":{"floor_height":3.2,"wall_thickness":0.2},"templates":t,
            "levels":[{"template":"T%d"%i,"elevation":3.2*i,"name":"L%d"%i} for i in range(levels)]}
for name,m in (("S2 typed 2, neighbour 3",model(2,20,25)),("S3 typed land, sold land",model(2,20,25))):
    b=c[name]["sent"]; rows=D.requirements_for(None,S_rows:=[] if name.startswith("S2") else c[name]["requirements"],b)
    print("##",name,"| design: 2 storeys, land 20 x 25 (exactly what he typed)")
    for i in R._program(m,b,rows)+BC.check(m,rows,b)[0]:
        row=next((r for r in rows if r.get("id")==i.get("requirement_id")),{})
        print("  BLOCKS",i["code"],row.get("metric"),row.get("expected") if not row.get("sides") else row["sides"],row.get("source_id"),"|",S.mismatch_message(m,row,i["code"]) or i.get("message"))
        print("     button «غيّر طلبي إلى ما في التصميم»:", S.designed_value(m,row.get("metric"),row,b) is not None, "| judge may excuse:", BC.judged_key(row) is not None)
