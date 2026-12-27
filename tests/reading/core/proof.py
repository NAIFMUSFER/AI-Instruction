# -*- coding: utf-8 -*-
"""harm.py and mirror.py asked of the buildings models.py kept, one line of JSON for each building, so that two
trees answer for the very same buildings and are compared line by line (compare.py).
    cd <tree>; PYTHONPATH=.:tests/remediation python3 proof.py out.jsonl models.jsonl ..."""
import json
import sys

sys.path.insert(0, "/home/user/wt/fx-out/r1/harness")
import harm as H     # noqa: E402
import mirror as M   # noqa: E402

SAY = H.say


def say(issue, known):          # harm.py's own, and whether the review only asks about it
    return dict(SAY(issue, known), ask=issue.get("ask"))


H.say = say


def review(model, text):
    """can_approve and the issues of the whole review."""
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    ws = PlanWorkspace(existing_geometry_verifier)
    rev = ws.propose(model, brief=text, requirements=H.rows_of(model, text), expected_head=None, note="harness")
    got = ws.review(rev.id)
    return got["can_approve"], got["issues"], got["scopes"]


def short(f):
    return None if f is None else {"code": f["code"], "message": f["message"], "ask": f.get("ask")}


def verdict(model, text, fact, right_stops, right_advice):
    v, f, aside = M.ask(model, {"text": text}, fact, right_stops, right_advice)
    if v == "STOPPED" and f.get("ask"):
        # asked, unless another finding about the fact holds
        plain = H.NEUTRAL[model["meta"]["type"]]
        control = {H.key(x) for x in H.whole(model, plain)}
        whole = [x for x in H.whole(model, text) if H.key(x) not in control and M.row_id(x) not in right_stops and M.about(x, fact)]
        held = next((x for x in whole if not x.get("ask")), None)
        v, f = ("STOPPED", held) if held else ("ASKED", f)
    return v, f, aside


out, right = open(sys.argv[1], "w", encoding="utf-8"), {}
for name in sys.argv[2:]:
    for line in open(name, encoding="utf-8"):
        rec = json.loads(line)
        if "model" not in rec:
            continue
        row = {"id": rec["id"], "what": rec.get("what"), "text": rec["text"]}
        try:
            can, issues, scopes = review(rec["model"], rec["text"])
            row.update(can=can, held=[[i["code"], i.get("message")] for i in issues if not i.get("ask") and i.get("severity") != "advisory"],
                       asked=[dict(i["ask"], code=i["code"], message=i["message"], requirement_id=i.get("requirement_id")) for i in issues if i.get("ask")])
            if not rec.get("what"):
                right = {"id": rec["id"], "stops": {M.row_id(f) for f in M.said_of(rec["model"], rec["text"])},
                         "advice": {M.row_id(f) for f in M.advice(rec["model"], rec["text"])}}
                row["control"] = [f["code"] + ": " + f["message"] for f in H.whole(rec["model"], H.NEUTRAL[rec["model"]["meta"]["type"]])]
            else:
                assert right["id"] == rec["id"]
                v, f, aside = verdict(rec["model"], rec["text"], rec["fact"], right["stops"], right["advice"])
                row.update(verdict=v, by=short(f), aside=short(aside), quote=rec["fact"]["quote"])
        except Exception as exc:
            row["error"] = "%s: %s" % (type(exc).__name__, exc)
        out.write(json.dumps(row, ensure_ascii=False, default=str) + "\n")
        out.flush()
