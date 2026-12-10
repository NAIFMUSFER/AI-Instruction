#!/usr/bin/env python3
"""Audit VB-03: no new hard-coded colours in the stylesheets.

A colour belongs in a token: a custom property defined in a :root block (the
light block, or the dark one inside @media). This counts the #hex literals each
stylesheet under public/ uses OUTSIDE its :root blocks (comments ignored) and
compares them with tools/css_hex_baseline.json:

- a file above its recorded count, or a new file with any, fails;
- a file below its recorded count also fails, until the baseline is lowered with
  --write, so the count can only go down.

  python3 tools/check_css_hex.py           # print the counts
  python3 tools/check_css_hex.py --check   # compare with the baseline (CI)
  python3 tools/check_css_hex.py --write   # record lower counts
"""
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "public"
BASELINE = ROOT / "tools" / "css_hex_baseline.json"
HEX = re.compile(r"#[0-9a-fA-F]{3,8}\b")


def outside_root(css):
    """The #hex literals of a stylesheet that are not inside a :root block."""
    css = re.sub(r"/\*.*?\*/", "", css, flags=re.S)
    kept, i, n = [], 0, len(css)
    for m in re.finditer(r":root\b[^{;}]*\{", css):
        if m.start() < i:
            continue
        kept.append(css[i:m.start()])
        depth, j = 1, m.end()
        while j < n and depth:
            depth += {"{": 1, "}": -1}.get(css[j], 0)
            j += 1
        i = j
    kept.append(css[i:])
    return HEX.findall("".join(kept))


def counts(public=PUBLIC):
    out = {}
    for p in sorted(public.rglob("*.css")):
        if "vendor" in p.relative_to(public).parts:
            continue   # public/vendor/ is filled at build time and is not ours
        out[p.relative_to(public.parent).as_posix()] = len(outside_root(p.read_text(encoding="utf-8")))
    return out


def compare(now, base):
    """Problems, in plain words; empty when the stylesheets hold to the baseline."""
    problems = []
    for path, n in sorted(now.items()):
        b = base.get(path, 0)
        if n > b:
            problems.append(f"{path}: {n} hard-coded colours outside :root, {b} allowed. "
                            "Use a token (var(--...)) defined in a :root block.")
        elif n < b:
            problems.append(f"{path}: {n} now, baseline {b}. Lower it: "
                            "python3 tools/check_css_hex.py --write")
    for path in sorted(set(base) - set(now)):
        problems.append(f"{path}: in the baseline but gone. Run --write.")
    return problems


def main(argv):
    now = counts()
    if "--write" in argv:
        base = json.loads(BASELINE.read_text(encoding="utf-8")) if BASELINE.exists() else {}
        raised = [p for p, n in now.items() if n > base.get(p, 0)]
        if base and raised:
            print("refusing to raise the baseline for: " + ", ".join(raised))
            return 1
        BASELINE.write_text(json.dumps(now, indent=2, sort_keys=True) + "\n", encoding="utf-8")
        print(f"wrote {BASELINE.relative_to(ROOT)}: {sum(now.values())} in {len(now)} files")
        return 0
    if "--check" in argv:
        problems = compare(now, json.loads(BASELINE.read_text(encoding="utf-8")))
        for p in problems:
            print("  ✗ " + p)
        print(f"CSS HEX: {sum(now.values())} outside :root in {len(now)} files; "
              + ("OK" if not problems else f"{len(problems)} problem(s)"))
        return 1 if problems else 0
    for path, n in sorted(now.items(), key=lambda kv: -kv[1]):
        print(f"{n:5d}  {path}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
