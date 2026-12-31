"""Validate ACS migration order against the reviewed baseline, without a DB.

Optional --stage creates a fresh local comparison directory. No history is
edited. A staged historical SQL file is always a copy from this repository,
including the three whose text requires review against the hosted source.
"""
from __future__ import annotations

import argparse
import csv
from datetime import datetime
import hashlib
from pathlib import Path
import re
import shutil

SUPABASE = Path(__file__).resolve().parents[1] / "supabase"
BASELINE_SIZE = 50
FILE = re.compile(r"([0-9]{8}|[0-9]{14})_([a-z][a-z0-9_]*)\.sql")


def validate(base=SUPABASE):
    with (base / "migration-history.csv").open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != BASELINE_SIZE:
        raise ValueError("Reviewed migration history is incomplete")
    paths = {p.name: p for p in (base / "migrations").glob("*.sql")}
    plan, names = [], set()
    previous = ""
    for index, row in enumerate(rows, 1):
        source = row["source"]
        version = row["version"]
        path = paths.pop(source, None)
        if not path or not FILE.fullmatch(source) or row["sequence"] != str(index):
            raise ValueError("Missing or out-of-order migration " + source)
        if not re.fullmatch(r"[0-9]{14}", version) or version <= previous:
            raise ValueError("Historical version conflict for " + source)
        if hashlib.sha256(path.read_bytes()).hexdigest() != row["source_sha256"]:
            raise ValueError("Historical SQL changed in " + source)
        _, name = source.split("_", 1)
        if name in names:
            raise ValueError("Repeated migration name " + source)
        names.add(name)
        previous = version
        plan.append((path, version + "_" + name))
    for source, path in sorted(paths.items()):
        version, _, name = source.partition("_")
        if not FILE.fullmatch(source) or len(version) != 14 or version <= previous or name in names:
            raise ValueError("New migration must have a unique increasing timestamp and name " + source)
        datetime.strptime(version, "%Y%m%d%H%M%S")
        names.add(name)
        previous = version
        plan.append((path, source))
    return plan


def stage(plan, directory):
    directory.mkdir(exist_ok=False)
    for path, filename in plan:
        shutil.copyfile(path, directory / filename)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--stage", type=Path, help="New local directory for a comparison using reviewed versions")
    args = parser.parse_args()
    plan = validate()
    print("Historical files checked", BASELINE_SIZE)
    print("New files since the reviewed snapshot", len(plan) - BASELINE_SIZE)
    for _, filename in plan[BASELINE_SIZE:]:
        print(filename)
    if args.stage:
        stage(plan, args.stage)
        print("Local comparison copies only. Verify current history and schema before deployment.")


if __name__ == "__main__":
    main()
