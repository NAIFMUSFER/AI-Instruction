import collections, shape, re, guards as G, acs_brief_check as BC, acs_plot_rules as PR
least = [re.compile(BC._AT_LEAST_BEFORE.pattern.removesuffix(r"\s*[:=]?\s*$")), re.compile(BC._LAND_LOW), re.compile(r"على\s+الاقل|كحد ادني|او اكثر|فاكثر")]
most = [re.compile(PR._AT_MOST_BEFORE.pattern.removesuffix(r"\s*[:=]?\s*$")), re.compile(BC._LAND_TOP), re.compile(r"على\s+الاكثر|كحد اقصي|او اقل|فاقل")]
c, both = collections.Counter(), []
for r in shape.TEXTS:
    st = collections.defaultdict(set)
    for f0 in r["facts"]:
        f = shape.fact(r, f0)
        if f["kind"] in ("element", "basement", "annex"): st[(f["kind"], f.get("role"), str(f.get("scope")))].add(f["state"])
        if f["kind"] == "unclear" or f.get("state") == "ruled_out": continue
        if not any(isinstance(f.get(k), (int, float)) for k in ("value", "area", "w", "total", "above", "width")): continue
        low = G.said(f["quote"]).low; lo, hi = any(p.search(low) for p in least), any(p.search(low) for p in most); b = f.get("bound", "exact")
        c[(b, "least" if lo else "", "most" if hi else "")] += 1
        if b == "exact" and (lo or hi): print("exact but limited", r["id"], f["kind"], f["quote"][:80].replace("\n", "/"))
    for k, v in st.items():
        if len(v) > 1: both.append((r["id"], k))
print(dict(c)); print("asked and refused, same thing and place:", both)
