"""One drawing, one size: the visitor's page and the server read a DXF's unit the same way.

Audit 2026-12-25: the page believed any unit the header states, so a drawing in millimetres
that says «metres» opened ten kilometres wide, while the server read it right. The rule is
acs_plan_dxf.units; public/app/core/plan-import.mjs holds its twin. Both read the same files
here. The page alone also looks at the doors a drawing swings: that one difference is held too.
No browser, no provider.
"""
import io
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
import ezdxf  # noqa: E402
import acs_plan_dxf as server  # noqa: E402

READ = """
import fs from 'node:fs';
import { readDxf, readUnit, DXF_UNITS, UNIT_M } from './public/app/core/plan-import.mjs';
const cases = JSON.parse(fs.readFileSync(0, 'utf8'));
console.log(JSON.stringify({ units: DXF_UNITS, metres: UNIT_M, read: cases.map((c) => readUnit(readDxf(c.text), c.longest, c.swings || [])) }));
"""


def drawing(insunits, longest, dimensions=()):
    """A closed outline of the given length in drawing units, with aligned dimensions
    (shown text, measured length), written the way a drawing program writes them."""
    doc = ezdxf.new("R2000", setup=True)
    if insunits is None:
        del doc.header["$INSUNITS"]
    else:
        doc.header["$INSUNITS"] = insunits
    space = doc.modelspace()
    space.add_lwpolyline([(0, 0), (longest, 0), (longest, longest / 2), (0, longest / 2)], close=True, dxfattribs={"layer": "ROOMS"})
    for i, (shown, measured) in enumerate(dimensions):
        space.add_aligned_dim(p1=(0, i), p2=(measured, i), distance=1, text=shown).render()
    out = io.StringIO()
    doc.write(out)
    return out.getvalue()


def cases():
    rows = []
    for code in (None, 0, 1, 2, 3, 4, 5, 6, 14, 21):                  # stated, unknown and missing units
        for longest in (0.004, 1.5, 2, 9, 40, 149, 151, 999, 1200, 9000, 40000, 160000, 2e6, 5e7):
            rows.append(dict(name="unit %s, %g long" % (code, longest), text=drawing(code, longest), longest=longest))
    for name, dims in (("millimetres shown in metres", [("5.20", 5200), ("3,00", 3000)]),
                       ("centimetres shown in metres", [("5.20 م", 520), ("3.00", 300), ("4", 400)]),
                       ("metres shown in centimetres", [("520", 5.2), ("300", 3)]),
                       ("metres shown in millimetres", [("5200", 5.2), ("3000", 3)]),
                       ("one dimension is no proof", [("5.20", 5200)]),
                       ("dimensions that disagree", [("5.20", 5200), ("3.00", 300)]),
                       ("two of three agree", [("5.20", 5200), ("3.00", 3000), ("4.00", 400)]),
                       ("the measured text itself", [("<>", 5200), ("<>", 3000)]),
                       ("a typed text beside the mark", [("<> 5.20", 5200), ("3.00 <>", 3000)]),
                       ("words without a number", [("باب", 900), ("نافذة", 1200)])):
        for code, longest in ((None, 12000), (None, 1200), (None, 12), (6, 12000), (4, 12), (4, 12000)):
            rows.append(dict(name="%s, unit %s, %g long" % (name, code, longest), text=drawing(code, longest, dims), longest=longest))
    return rows


def main():
    rows = cases()
    run = subprocess.run(["node", "--input-type=module", "-e", READ], cwd=ROOT, input=json.dumps(rows), text=True, capture_output=True, timeout=120)
    assert run.returncode == 0, run.stderr[-3000:]
    page = json.loads(run.stdout)
    assert {int(k): v for k, v in page["units"].items()} == server.INSUNITS, "the same unit codes"
    assert page["metres"] == server.TO_M, "the same lengths"
    wrong, seen = [], {}
    for row, got in zip(rows, page["read"]):
        want = server.units(server.load(row["text"].encode("utf-8")), row["longest"])
        seen[want["source"]] = seen.get(want["source"], 0) + 1
        if (got["code"], got["source"]) != (want["code"], want["source"]):
            wrong.append("%s: page %s, server %s" % (row["name"], got, want))
    assert not wrong, "\n".join(wrong)
    assert all(seen.get(s, 0) >= 3 for s in ("file", "dimensions", "assumed", None)), "every way of reading is met: %s" % seen

    # The page's own witness: doors a drawing swings, nine metres wide in the stated unit.
    doors = [dict(text=drawing(5, 12000), longest=12000, swings=[900, 900, 800]), dict(text=drawing(5, 1200), longest=1200, swings=[90, 90, 80]),
             dict(text=drawing(5, 12000), longest=12000, swings=[900])]
    run = subprocess.run(["node", "--input-type=module", "-e", READ], cwd=ROOT, input=json.dumps(doors), text=True, capture_output=True, timeout=120)
    assert run.returncode == 0, run.stderr[-3000:]
    assert [(r["code"], r["source"]) for r in json.loads(run.stdout)["read"]] == [("mm", "doors"), ("cm", "file"), ("cm", "file")]
    print("PASS one drawing, one unit: %d files read alike by the page and the server %s" % (len(rows), seen))


if __name__ == "__main__":
    main()
