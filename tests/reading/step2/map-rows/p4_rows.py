"""P4: which rows today's readers make of one short sentence for each kind, scope and bound: the server's
(acs_agent_designer.brief_rows, which is extract and the absent and cap rows in it), the plot rules' and the layout's."""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import acs_agent_designer as D
import acs_plot_rules as P
import acs_brief_check as B

KEEP = ("expected", "role", "family", "level", "bound", "max", "side", "sides", "count", "key", "when", "by_use", "of", "low", "words", "per_unit", "master")
for title, scope, text in json.load(open(os.path.join(HERE, "texts.json"), encoding="utf-8")):
    rows = D.brief_rows(text, [])
    print("%-26s %-9s %s" % (title, scope, text))
    for r in rows:
        print("      server  ", r["metric"], {k: r[k] for k in KEEP if r.get(k) is not None}, "«%s»" % r["evidence"][:50])
    if not rows:
        print("      server   NO ROW")
    plot = {"streets": [s for s in (P.brief_streets(text) or ())] if hasattr(P, "brief_streets") else None}
    said = P.stated_setbacks(text, "S")
    if plot["streets"] or said or P.stated_coverage(text):
        print("      plot     streets", plot["streets"], "setbacks", said, "coverage", P.stated_coverage(text))
