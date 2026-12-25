#!/usr/bin/env python3
"""Write every generated browser block again and fail when a committed file changes.

    python3 tools/regenerate_blocks.py        run by tests/deploy/verify_deploy.sh

Covers every tools/build_*.py that has no ``--check`` of its own (CI runs the ones that
do), so a new generator is covered on the day it is added. The list used to be kept by
hand and missed one: a change in its source reached no customer and every check passed.
The files are left as the generators wrote them: commit them when the source is right.
"""
from pathlib import Path
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def shipped():
    return {p.relative_to(ROOT).as_posix(): p.read_bytes()
            for p in sorted((ROOT / "public").rglob("*"))
            if p.is_file() and "vendor" not in p.relative_to(ROOT).parts}


def main():
    scripts = [p for p in sorted((ROOT / "tools").glob("build_*.py"))
               if "--check" not in p.read_text(encoding="utf-8")]
    bad, before = 0, shipped()
    for script in scripts:
        ran = subprocess.run([sys.executable, str(script)], cwd=ROOT, capture_output=True, text=True)
        after = shipped()
        changed = sorted(n for n in before.keys() | after.keys() if before.get(n) != after.get(n))
        before = after
        if ran.returncode:
            print("  ✗ tools/%s FAILED: %s" % (script.name, " ".join((ran.stderr or ran.stdout).split())[-300:]))
        for name in changed:
            print("  ✗ %s is not what tools/%s writes from its source" % (name, script.name))
        bad += bool(ran.returncode or changed)
    print("regenerated: %d generator(s) agree with the committed files, %d do not"
          % (len(scripts) - bad, bad))
    return 1 if bad or not scripts else 0


if __name__ == "__main__":
    sys.exit(main())
