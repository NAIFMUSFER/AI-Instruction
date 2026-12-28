"""Prototype behind CONTRACT.md section A: the worked example's exact output. Not the product."""
import json, pathlib, re, sys
HERE = pathlib.Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent / "map-guards")]
import acs_brief_check as BC
import guards as G, gaps, shape
MARK, IN = "brief:read", {"flat": " في كل شقة", "floor": " في كل دور", "basement": " في القبو", "annex": " في الملحق"}
FAMILY = {"bedroom": "bedroom", "majlis": "majlis", "kitchen": "kitchen", "bathroom": "bathroom"}
KEY = {"lift": "elevator", "pool": "pool"}
RANK = ["plot", "building", "storeys", "basement", "annex", "flats", "refusal", "rooms", "room_size", "room_area", "parking"]
f_ = BC._f

def scope(row, text):
    s = row.get("scope")
    return text + (IN.get(s, "") if s != "storey" else " في " + BC.floor_name(row["level"]))

def around(text, a, b, limit=60):
    him = G.said(text); x, y = him.where[a], him.where[b - 1] + 1
    stop = "\n.،؛:"
    while x and text[x - 1] not in stop: x -= 1
    while y < len(text) and text[y] not in stop: y += 1
    s = text[x:y].strip()
    return s if len(s) <= limit else BC.ar_cut(s, limit) if hasattr(BC, "ar_cut") else s[:limit].rsplit(" ", 1)[0] + "…"

def rows_of(text, n, f):
    him = G.said(text); a, b = G.places(text, f["quote"])[0]; x, y = him.where[a], him.where[b - 1] + 1
    row = {"id": "read-%d" % n, "metric": None, "source": "requested", "source_id": MARK, "confirmed": True, "evidence": text[x:y], "source_span": {"start": x, "end": y}}
    k, s = f["kind"], f.get("scope", "building")
    if f.get("bound", "exact") != "exact": row["bound"] = f["bound"]
    if s.startswith("storey:"): row["level"] = int(s[7:])
    elif s != "building": row["scope"] = s
    if k == "plot": row.update(metric="stated_plot_m", expected=f["w"] * f["d"], sides=[f["w"], f["d"]], label="أبعاد الأرض", shown=BC._pair(f["w"], f["d"]))
    if k == "street": row.update(metric="stated_street", expected=1, side=f["side"], width=f["width"], label="الشارع", shown="من %s، عرضه %s م" % (BC.SIDE_NAME[f["side"]], f_(f["width"])))
    if k == "storeys":
        total = f.get("total") or f.get("ground", 0) + f.get("above", 0)
        row.update(metric="level_count", expected=total, label="عدد الأدوار", shown=BC.storeys_said(total) + (" (أرضي + %d)" % f["above"] if f.get("above") and f.get("ground") else ""))
    if k == "flats": row.update(scope=s) if not s.startswith("storey:") else None
    if k == "flats": row.update(metric="stated_units_per_level", expected=f["value"], label="عدد الشقق", shown=str(f["value"]))
    if k == "rooms": row.update(metric="stated_room_count", expected=f["value"], label=BC._PLURAL[FAMILY[f["role"]]], shown=str(f["value"]), family=FAMILY[f["role"]])
    if k == "room_size": row.update(metric="stated_room_size_m", expected=f["w"] * f["d"], sides=[f["w"], f["d"]], family=FAMILY[f["role"]], count=f.get("count", 1), basis="clear", label="مقاس " + BC.FAMILIES[FAMILY[f["role"]]][2], shown=BC._pair(f["w"], f["d"]) + " " + BC.BASIS_AR["clear"])
    if k in ("element", "basement", "annex"):
        key = KEY.get(f.get("role"), f["kind"] if k != "element" else None)
        if f["state"] == "ruled_out": row.update(metric="stated_space_absent", expected=0, key=key, label=BC._ABSENT_LABEL[key], shown=BC.ABSENT_SHOWN)
        else: row.update(metric="stated_space_present", expected=f.get("value", 1), key=key, label=BC._ABSENT_LABEL[key], shown="موجود")
    return row

def understood(row):
    m = row["metric"]
    if m == "level_count": return row["shown"]
    if m == "stated_street": return "شارع " + row["shown"]
    if m == "stated_units_per_level": return scope(row, BC.counted(row["expected"], "unit"))
    if m == "stated_room_size_m" and row.get("scope"): return BC.understood(row) + "،" + IN[row["scope"]]
    return scope(row, BC.understood(row))

def check(text, reply):
    lines, asks = [], []
    for n, f in enumerate(reply["facts"], 1):
        why = [g for g, h in (("G1", G.g1(text, f) or bool(f.get("scope_quote")) and not G.places(text, f["scope_quote"]) or f.get("scope", "building") != "building" and not f.get("scope_quote")),
                              ("G2", shape.g2(f)), ("G4", G.g4_line(f)), ("G5", G.g5(text, f)), ("G6", G.g6(text, f))) if h]
        row = rows_of(text, n, f) if "G1" not in why else None
        lines.append({"n": n, "state": "ask" if why else "read", "why": why, "text": understood(row), "quote": f["quote"], "row": None if why else row})
        if why == ["G5"]: asks.append({"n": n, "quote": f["quote"], "text": "كتبتَ «%s». هل هذا العدد لكل دور أم للمبنى كله؟" % f["quote"]})
    him = G.said(text)
    held = reply["facts"] + reply["not_asked"]
    spans = G.held(text, held)
    m = [(a, b) for a, b in G.g3(text, held)] + [(a, b) for a, b in G.g4(text, reply["facts"]) if not any(x < b and a < y for x, y in spans)]
    return lines, asks, list(dict.fromkeys(around(text, a, b) for a, b in sorted(m)))

TEXT = ("أرضنا 18 في 27 متر، والشارع من جهة الغرب عرضه 15 متر.\n"
        "نريدها عمارة سكنية: أرضي و٣ أدوار فوقه، وبكل دور شقتان.\n"
        "الشقة الواحدة فيها ٣ غرف نوم ومجلس ٤ × ٥٫٥.\n"
        "مصعد واحد، ومن غير قبو، وصالة رياضة 40 م².\n"
        "بيتنا الحالي فيه مسبح ولا نريد مثله.")
REPLY = {"schema": "acs.facts/1", "building_type": "apartment", "type_quote": "عمارة سكنية", "facts": [
    {"kind": "plot", "w": 18, "d": 27, "quote": "أرضنا 18 في 27 متر"},
    {"kind": "street", "side": "W", "width": 15, "quote": "والشارع من جهة الغرب عرضه 15 متر"},
    {"kind": "storeys", "ground": 1, "above": 3, "quote": "أرضي و٣ أدوار فوقه"},
    {"kind": "flats", "scope": "building", "value": 2, "quote": "وبكل دور شقتان"},
    {"kind": "rooms", "role": "bedroom", "scope": "flat", "value": 3, "quote": "٣ غرف نوم", "scope_quote": "الشقة الواحدة"},
    {"kind": "room_size", "role": "majlis", "scope": "flat", "w": 4, "d": 5.5, "quote": "ومجلس ٤ × ٥٫٥", "scope_quote": "الشقة الواحدة"},
    {"kind": "element", "role": "lift", "state": "asked", "value": 1, "quote": "مصعد واحد"},
    {"kind": "basement", "state": "ruled_out", "quote": "ومن غير قبو"},
    {"kind": "element", "role": "pool", "state": "ruled_out", "quote": "بيتنا الحالي فيه مسبح ولا نريد مثله"}],
    "not_asked": []}
if __name__ == "__main__":
    known = [t["text"] for t in shape.TEXTS]
    for f in REPLY["facts"]: print("in corpus:", sum(bool(G.places(t, f["quote"])) for t in known), f["quote"])
    lines, asks, left = check(TEXT, REPLY)
    for l in lines: print(json.dumps({k: v for k, v in l.items() if k != "row"}, ensure_ascii=False))
    for l in lines:
        if l["row"]: print(json.dumps(l["row"], ensure_ascii=False))
    print(json.dumps(asks, ensure_ascii=False)); print(json.dumps(left, ensure_ascii=False))

    import acs_programs as P
    TITLES = ["الأرض والموقع", "المبنى والأدوار", "الغرف والعناصر", "ما لا تريده", "نحتاج تأكيدك", "ذكرتَه ولم نضعه في بند", "قرأناه ولم نعدّه طلبًا"]
    WHERE = {"plot": 0, "street": 0, "setback": 0, "entrance": 0, "storeys": 1, "flats": 1, "building": 1, "height": 1}
    print(P.program("apartment"))
    secs = {t: [] for t in TITLES}
    for l, f in zip(lines, REPLY["facts"]):
        i = 4 if l["state"] == "ask" else 3 if f.get("state") == "ruled_out" else WHERE.get(f["kind"], 2)
        secs[TITLES[i]].append(l["quote"] if i == 4 else l["text"])
    secs[TITLES[5]] = left
    print("نوع المبنى |", P.program(REPLY["building_type"])["name_ar"])
    for t, v in secs.items(): print(t, "|", " / ".join(v))
    r = [l for l in lines if l["n"] == 5][0]["row"]
    import acs_brief_check as B
    for n in (1, 2, 3, 4, 11): print(B.level_max_kept(n), "|", B.storeys_said(n))
