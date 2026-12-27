import sys, json
sys.path.insert(0, "/home/user/wt/ra-core")
import acs_brief_check as B
print([(p[0], p[4]) for p in B.PRESENCE])
print([(c["family"], c["label"]) for c in B.ROOM_WORDS["counts"]])
print({k: v[2] for k, v in B.FAMILIES.items()})
seen = {}
for n in ("home", "flats", "work"):
    for line in open("/home/user/wt/fx-out/r1/texts/%s.jsonl" % n, encoding="utf-8"):
        rec = json.loads(line)
        for r in B.rows_for([], rec["text"]) or []:
            pass
        for r in B.extract(rec["text"], []):
            k = (r["metric"], r.get("label"), r.get("bound"), bool(r.get("level") is not None))
            seen.setdefault(k, []).append((r.get("expected"), r.get("shown"), " ".join(str(r.get("evidence")).split())[:70], {a: r[a] for a in ("key","family","level","count","max","by_use","when","also","accessible_one","per_unit","basis","tolerance","side","role") if a in r}))
for k in sorted(seen, key=str):
    print(len(seen[k]), k)
    for x in seen[k][:2]:
        print("     ", x)
