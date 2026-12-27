import sys; sys.path.insert(0, '/home/user/wt/fx-out/r1/maps/proofs')
from srv_base import *
def typed(metric, value, words, i=0, src='brief:form'):
    return {"id": "%s-%d" % (metric, i), "metric": metric, "expected": value, "confirmed": True, "source": "requested", "source_id": src,
            "evidence": words, "source_span": {"start": 0, "end": 1}, "label": metric, "unit": "m", "scope": "building"}
