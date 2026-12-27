# If the page sent the typed value as a brief:form row although the words read otherwise (step 1): does the server keep it?
import acs_designer_workspace as W, acs_agent_designer as D, acs_brief_check as BC, acs_plan_review as R
def body(words, vals):
    b=words; rows=[]
    lab={"site_width_m":"عرض الموقع (م)","site_depth_m":"عمق الموقع (م)","level_count":"عدد الأدوار"}
    for m,v in vals:
        ev="%s: %s"%(lab[m],v); start=len(b)+1; b=b+"\n"+ev
        rows.append({"id":"stated-"+m,"metric":m,"expected":v,"evidence":ev,"source_id":"brief:form","source_span":{"start":start,"end":start+len(ev)},"source":"requested","confirmed":True})
    return b,rows
for words,vals in (("نبي فيلا، وبيت جارنا 3 أدوار يكشف علينا، وفيها مجلس وصالة",[("level_count",2)]),
                   ("بعت أرض 15 × 20 م واشتريت غيرها، وأبي فيلا فيها مجلس",[("site_width_m",20),("site_depth_m",25),("level_count",2)])):
    b,rows=body(words,vals); print("##",words,vals)
    for told in (None,"as_written"):
        cmd={"action":"design","job_id":"j","brief":b,"expected_head":None,"confirmed":True,"requirements":rows}
        d=[]
        W.held_rows({"action":"design_rows","brief":b,"requirements":rows,"as_written":True},d)
        if told: cmd["as_written"]=[t for _,t in d] or ["x"]
        try:
            out=W.design_command(cmd); print("  ",told,"starts:",[(r["metric"],r.get("expected"),r.get("source_id")) for r in D.requirements_for(None,out["requirements"],b)])
        except Exception as e: print("  ",told,"REFUSED",getattr(e,"code",""),e)
    print("   doubts the free call returns:",d)
