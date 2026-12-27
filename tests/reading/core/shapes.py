# -*- coding: utf-8 -*-
"""Every distinct shape of what a customer is asked, over the buildings that models.py kept.
    cd <tree>; PYTHONPATH=. python3 shapes.py [--check] models.jsonl ...
--check: the description's check alone; else the whole review. One example is printed of each shape; a shape is
the code, the metric and the pieces with their numbers taken out."""
import collections
import json
import re
import sys

import acs_agent_designer as AD
import acs_brief_check as BC

names = [a for a in sys.argv[1:] if not a.startswith("--")]
seen, count = {}, collections.Counter()
bare = lambda t: re.sub(r"[\d.]+", "#", str(t))
held = collections.Counter()
for name in names:
    for line in open(name, encoding="utf-8"):
        r = json.loads(line)
        if "model" not in r:
            continue
        model, text = r["model"], r["text"]
        rows = AD.requirements_for(model, (), text)
        known = {q.get("id"): q for q in list(rows) + list(BC.rows_for(rows, text))}
        if "--check" in sys.argv:
            issues = BC.check(model, rows, text)[0]
        else:
            from acs_plan_bridge import existing_geometry_verifier
            from acs_plan_review import PlanWorkspace
            ws = PlanWorkspace(existing_geometry_verifier)
            rev = ws.propose(model, brief=text, requirements=rows, expected_head=None, note="harness")
            issues = ws.review(rev.id)["issues"]
        for f in issues:
            a = f.get("ask")
            metric = (known.get(f.get("requirement_id")) or {}).get("metric")
            if not a:
                held[(f["code"], metric)] += 1
                continue
            k = (f["code"], metric, bare(a["understood"]), bare(a["drawn"]), bare(a["tick"]), a["own"], a["size"], a["held_out"], bool(a["said"]))
            count[k] += 1
            seen.setdefault(k, (r["id"], a, f["message"]))
for k in sorted(seen, key=str):
    rid, a, message = seen[k]
    print("%s %s %s x%d %s\n   كتبت: %s\n   فهمنا: %s | في التصميم: %s | علامة: %s" % (
        k[0], k[1], rid, count[k], "".join(n[0] for n in ("own", "size", "held_out") if a[n]), a["said"], a["understood"], a["drawn"], a["tick"]))
print("\nasked shapes %d; held: %s" % (len(seen), dict(held)))
