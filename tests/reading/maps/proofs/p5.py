# The quick run's land block: what the brief's words fill is stamped as his own («user») and comes back into the boxes.
import json, acs_plot_rules as P, acs_brief_reader as B
req=[{"id":"w","metric":"site_width_m","expected":20,"confirmed":True,"source":"requested"},{"id":"d","metric":"site_depth_m","expected":25,"confirmed":True,"source":"requested"},{"id":"l","metric":"level_count","expected":2,"confirmed":True,"source":"requested"}]
empty={"streets":[],"setbacks_m":{},"parking":{"placement":"none"},"landing_entries":False}
for brief in ("فيلا دورين فيها مجلس، والجار مخلي ارتداد 4 م من كل الجهات","فيلا دورين فيها مجلس، والمسجد مقابلنا شارع 30 م من الشمال"):
    r=P.resolve(empty,brief,req,"A",brief_words=True)
    print("##",brief); print("  stamped:",{k:r.get(k) for k in ("streets","street_source","street_width_m","street_width_source","setbacks_m","setback_sources")})
    print("  plot_input (what the page's boxes are filled from on another device):",json.dumps(B.plot_input(r),ensure_ascii=False))
