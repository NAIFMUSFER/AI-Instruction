# -*- coding: utf-8 -*-
"""Every right building and every building with one fact broken, drawn once and kept (a copy of the harness's own
steps: harm.one and mirror.broken), so that two trees are asked about the very same buildings.
    cd <tree>; PYTHONPATH=.:tests/remediation python3 models.py out.jsonl texts.jsonl ..."""
import json
import sys

sys.path.insert(0, "/home/user/wt/fx-out/r1/harness")
import build as B    # noqa: E402
import harm as H     # noqa: E402
import mirror as M   # noqa: E402

with open(sys.argv[1], "w", encoding="utf-8") as out:
    put = lambda **k: (out.write(json.dumps(k, ensure_ascii=False) + "\n"), out.flush())
    for rec in B.read(sys.argv[2:]):
        try:
            right, _ = B.build(rec, good=lambda m: len(H.whole(m, H.NEUTRAL[m["meta"]["type"]])))
        except B.CannotBuild as exc:
            put(id=rec["id"], left=str(exc)[:200])
            continue
        right = B.plain(right)
        put(id=rec["id"], text=rec["text"], model=right)
        for i, what, changed in M.breaks(rec):
            model, why = M.broken(rec, i, changed)
            if model is not None:
                put(id=rec["id"], text=rec["text"], model=model, what=what, fact=rec["facts"][i])
