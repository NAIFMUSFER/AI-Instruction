import collections, shape, acs_type_scopes as TS
c, long_ = collections.Counter(), 0
for r in shape.TEXTS:
    try: TS.refuse_closed(r["text"], None); c["open"] += 1
    except Exception as e: c[getattr(e, "code", type(e).__name__)] += 1
    long_ = max(long_, len(r["text"])); c["short"] += len(r["text"].strip()) < 20
print(dict(c), "longest", long_)
