"""G8 tried on the labels: a line's bound against the product's own at-least / at-most words standing right before its number."""
import collections, shape, guards as G, acs_brief_check as BC, acs_plot_rules as PL
LEAST, MOST = BC._AT_LEAST_BEFORE, PL._AT_MOST_BEFORE
print(LEAST.pattern); print(MOST.pattern)
c, out = collections.Counter(), []
for r in shape.TEXTS:
    him = G.said(r["text"])
    for f0 in r["facts"]:
        f = shape.fact(r, f0)
        if f["kind"] == "unclear" or f.get("state") == "ruled_out": continue
        vals = [f[k] for k in ("value", "area", "w", "total", "above") if isinstance(f.get(k), (int, float))]
        if not vals: continue
        spots = G.places(r["text"], f["quote"])
        if not spots: continue
        a, b = spots[0]; seg = him.flat[a:b] if len(him.flat) == len(him.low) else him.low[a:b]
        b0 = f.get("bound", "exact"); nums = [m for m in G.numbers(him.low) if a <= (m[0]) < b]
        said_ = set()
        for m in nums:
            p = m[0]
            before = him.low[:p]
            if LEAST.search(before): said_.add("min")
            if MOST.search(before): said_.add("max")
        c[(b0, tuple(sorted(said_)))] += 1
        if said_ and b0 not in said_ and b0 != "about" or (b0 in ("min", "max") and said_ and b0 not in said_): out.append((r["id"], f["kind"], b0, sorted(said_), f["quote"][:70]))
for k, v in sorted(c.items(), key=str): print(k, v)
for o in out: print(o)
