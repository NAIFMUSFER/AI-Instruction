# -*- coding: utf-8 -*-
"""What the review says of every building in the repository, under two versions of the code.

A change to one rule can block a building that a customer already holds. Before a release,
this reviews every synthetic building kept in the repository with the published version and
with the new one, and lists each building whose answer changed.

    python3 tools/review_compare.py origin/main              the published code against this folder
    python3 tools/review_compare.py v1 v2                    any two commits, tags or folders
    python3 tools/review_compare.py origin/main --words      also the notes whose wording changed

A listed building needs a reason that is one of the release's own changes. The exit code is
1 when a building that could be approved no longer can be, or can no longer be reviewed.

It works from the repository alone: no network, no key, no paid request, nothing written
outside a temporary folder. Both versions review the same buildings, those of this folder.
"""
import argparse
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tarfile
import tempfile

ROOT = Path(__file__).resolve().parents[1]


def buildings(root=ROOT):
    """{name: building}: every plan in the JSON files of tests/ and docs/delivery/, and the
    ones the tests build in Python."""
    found = {}

    def walk(value, name):
        if isinstance(value, dict):
            if isinstance(value.get("floors"), (dict, list)) and any(k in value for k in ("site", "plate", "building")):
                found[name] = value
                return
            for key, item in value.items():
                walk(item, "%s/%s" % (name, key))
        elif isinstance(value, list):
            for k, item in enumerate(value):
                walk(item, "%s/%d" % (name, k))

    for folder in ("tests", "docs/delivery"):
        for path in sorted((root / folder).rglob("*")):
            if path.suffix in (".json", ".building") and path.is_file():
                try:
                    walk(json.loads(path.read_text(encoding="utf-8")), str(path.relative_to(root)))
                except ValueError:             # a file that is broken on purpose
                    pass
    sys.path[:0] = [str(root), str(root / "tests/remediation")]
    import facts_buildings
    import typology_fixtures
    for kind, make in facts_buildings.KINDS.items():
        found["facts_buildings/" + kind] = make()
    for kind in ("office", "mixed_use", "school", "mosque", "hotel"):
        found["typology_fixtures/" + kind] = getattr(typology_fixtures, kind)()
    return found


# What a note does to the approval: it stops it, it is asked about first (a difference from his
# words, marked ``ask``), or it is only told.
KINDS = {"issues": "blocks", "asked": "asks", "advisories": "advises"}


def answers(plans):
    """{name: {"can", "issues", "asked", "advisories"} or {"error"}}, by the code that is on sys.path."""
    from acs_plan_bridge import existing_geometry_verifier
    from acs_plan_review import PlanWorkspace
    out = {}
    for name, plan in plans.items():
        try:
            # No version is approved before its requirements are confirmed: here, the storeys it has.
            storeys = [l for l in plan.get("levels") or [] if not (isinstance(l, dict) and l.get("kind") == "roof")]
            asked = {"id": "storeys", "metric": "level_count", "source": "inferred", "confirmed": True, "expected": len(storeys)}
            workspace = PlanWorkspace(existing_geometry_verifier)
            revision = workspace.propose(plan, brief="مخطط", requirements=[asked] if storeys else [], expected_head=None,
                                         note="review_compare")
            said = workspace.review(revision.id)
            stops = said.get("issues") or []
            kinds = {"issues": [n for n in stops if not n.get("ask")], "asked": [n for n in stops if n.get("ask")],
                     "advisories": said.get("advisories") or []}
            out[name] = {"can": bool(said.get("can_approve")),
                         **{kind: sorted([n.get("code") or "", n.get("message") or ""] for n in notes) for kind, notes in kinds.items()}}
        except Exception as exc:                # a plan the code cannot read is an answer too
            out[name] = {"error": "%s: %s" % (type(exc).__name__, str(exc)[:200])}
    return out


def version(name, folder):
    """The root of one version: a folder as it stands, or a commit unpacked into ``folder``."""
    if Path(name).is_dir():
        return Path(name).resolve()
    packed = subprocess.run(["git", "-C", str(ROOT), "archive", "--format=tar", name], capture_output=True)
    if packed.returncode:
        raise SystemExit("review_compare: %s is neither a folder nor a commit here: %s" % (name, packed.stderr.decode().strip()))
    with tarfile.open(fileobj=io.BytesIO(packed.stdout)) as tar:
        tar.extractall(folder, filter="data")
    return Path(folder)


def review(root, plans, folder):
    """The answers of the version at ``root``, in a process of its own that sees no key."""
    asked, told = Path(folder, "plans.json"), Path(folder, "answers.json")
    asked.write_text(json.dumps(plans, ensure_ascii=False), encoding="utf-8")
    env = {k: os.environ[k] for k in ("PATH", "HOME", "LANG", "TMPDIR", "SYSTEMROOT") if k in os.environ}
    subprocess.run([sys.executable, str(Path(__file__).resolve()), "--answer", str(root), str(asked), str(told)],
                   cwd=str(root), env={**env, "ACS_ENV": "test", "PYTHONDONTWRITEBYTECODE": "1"}, check=True)
    return json.loads(told.read_text(encoding="utf-8"))


def state(answer):
    if "error" in answer:
        return "cannot be reviewed"
    if not answer["can"]:
        return "blocked"
    return "can be approved once asked" if answer.get("asked") else "can be approved"


def changes(old, new):
    """[{"name", "was", "now", "worse", "came", "went", "reworded"}] for the buildings whose
    answer changed; came and went are [(kind, code, message)], one row for each note more or less."""
    out = []
    for name in sorted(old):
        a, b = old[name], new[name]
        if a == b:
            continue
        came, went, reworded = [], [], []
        for kind in KINDS:
            before, after = list(a.get(kind) or []), list(b.get(kind) or [])
            for note in [n for n in after if n in before]:
                before.remove(note)
                after.remove(note)
            for code, message in list(after):              # the same note in other words
                twin = next((n for n in before if n[0] == code), None)
                if twin:
                    before.remove(twin)
                    after.remove([code, message])
                    reworded.append((kind, code, twin[1], message))
            came += [(kind, *n) for n in after]
            went += [(kind, *n) for n in before]
        was, now = state(a), state(b)
        out.append({"name": name, "was": was, "now": now, "came": came, "went": went, "reworded": reworded,
                    "worse": was != now and (now == "blocked" and was.startswith("can be approved") or now == "cannot be reviewed"),
                    "error": b.get("error") or a.get("error")})
    return out


def told(rows, total, words=False):
    """The list a person reads before a release."""
    verdicts = [r for r in rows if r["was"] != r["now"]]
    notes = [r for r in rows if r["was"] == r["now"] and (r["came"] or r["went"] or r["error"])]
    wording = [r for r in rows if r not in verdicts and r not in notes]
    lines = ["%d buildings reviewed: %d change their verdict, %d keep it with other notes, %d with other words only."
             % (total, len(verdicts), len(notes), len(wording))]
    for title, group in (("VERDICT", verdicts), ("NOTES", notes), ("WORDS", wording if words else [])):
        for row in group:
            lines.append("%s%s  %s: %s -> %s" % ("! " if row["worse"] else "  ", title, row["name"], row["was"], row["now"]))
            if row["error"]:
                lines.append("        %s" % row["error"])
            for sign, listed in (("+", row["came"]), ("-", row["went"])):
                lines += ["      %s %-7s %s: %s" % (sign, KINDS[kind], code, message)
                          for kind, code, message in listed]
            if words:
                for _, code, before, after in row["reworded"]:
                    lines += ["      ~ %s: %s" % (code, before), "        %s  %s" % (" " * len(code), after)]
    return "\n".join(lines)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0], formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("old", help="a commit, a branch, a tag or a folder")
    parser.add_argument("new", nargs="?", default=str(ROOT), help="the same; this folder when it is left out")
    parser.add_argument("--words", action="store_true", help="list the notes whose wording changed")
    asked = parser.parse_args(argv)
    plans, said = buildings(), []
    for name in (asked.old, asked.new):
        with tempfile.TemporaryDirectory() as code, tempfile.TemporaryDirectory() as folder:
            said.append(review(version(name, code), plans, folder))
    rows = changes(*said)
    print(told(rows, len(plans), asked.words))
    return 1 if any(row["worse"] for row in rows) else 0


if __name__ == "__main__":
    if sys.argv[1:2] == ["--answer"]:
        code_root, plans_file, answers_file = sys.argv[2:5]
        # The version under review answers with its own modules, never with those beside this file.
        sys.path[0:1] = [code_root, os.path.join(code_root, "tools")]
        Path(answers_file).write_text(json.dumps(answers(json.loads(Path(plans_file).read_text(encoding="utf-8"))),
                                                 ensure_ascii=False), encoding="utf-8")
    else:
        sys.exit(main())
