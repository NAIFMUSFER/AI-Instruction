import json, acs_designer_workspace as W, acs_agent_designer as D, acs_brief_check as BC
for c in json.load(open('/home/user/wt/tmp/map_bodies.json')):
    d=[]
    body={"action":"design_rows","brief":c["sent"],"as_written":True}
    if c["requirements"]: body["requirements"]=c["requirements"]
    try: listed=[(r["label"],r["shown"],'adv' if r.get('advisory') else 'HELD') for r in W.held_rows(dict(body), d)]
    except Exception as e: listed="REFUSED %s %s"%(getattr(e,'code',''),e)
    said=list(dict.fromkeys(c["doubts"]+[t for _,t in d]))
    cmd={"action":"design","job_id":"j","brief":c["sent"],"expected_head":None,"confirmed":True}
    if c["requirements"]: cmd["requirements"]=c["requirements"]
    if said: cmd["as_written"]=said
    try:
        out=W.design_command(cmd); rows=D.requirements_for(None,out.get("requirements") or [],c["sent"])
        got=[(r["metric"],r.get("family") or r.get("key") or '',r.get("expected") if not r.get("sides") else r["sides"],r.get("source_id"),(r.get("evidence") or '')[:40], 'judge may excuse' if BC.judged_key(r) else 'NO judge', 'accept button' if r["metric"] in BC.ACCEPTABLE or r["metric"] in W.STATED_METRICS else 'NO button') for r in rows]
    except Exception as e: got="REFUSED %s %s"%(getattr(e,'code',''),e)
    print("##",c["name"]); print("  listed:",listed); print("  doubts:",said)
    for g in (got if isinstance(got,list) else [got]): print("   ",g)
