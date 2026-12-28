"""Offline staging only. No credentials, database execution, upload or overwrite.

Input has database.dump, inventory.json and the two private object directories.
Keep the digest returned by seal in a separate trusted location. A checksum
kept with the files alone would not authenticate a backup.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import shutil
import sys
import uuid
from pathlib import Path

PLANS, DESIGNS = "acs-plan-sources", "acs-design-files"
FORMAT = "ACS-archive-v1"
SHA = re.compile(r"[0-9a-f]{64}")
# OpenAI's interruption and review records are private sidecars, deliberately
# omitted from a customer's delivery manifest. Still include them in the seal.
PRIVATE = frozenset({"file_answerasreceived", "file_reviewofthesefiles"})
FILE = re.compile(r"file_[a-zA-Z0-9]{8,64}")


def require(condition):
    if not condition:
        raise ValueError("inconsistent backup")


def valid_object(key):
    bucket, project, group, part = key.split("/")
    require(str(uuid.UUID(project)) == project and str(uuid.UUID(group)) == group)
    if bucket == PLANS:
        require(part in {"original", "preview"})
    else:
        require(bucket == DESIGNS and (part in {"capture", "render", "video", "manifest.json"} or FILE.fullmatch(part)))


def fingerprint(path):
    digest = hashlib.sha256()
    size = 0
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            digest.update(chunk)
            size += len(chunk)
    return digest.hexdigest(), size


def inventory(root):
    """Reconcile SQL records, object bytes and design delivery manifests."""
    require(root.is_dir() and not root.is_symlink())
    paths = set()

    def collect(directory):
        for item in directory.iterdir():
            require(not item.is_symlink())
            if item.is_dir():
                require(len(item.relative_to(root).parts) <= 3)
                collect(item)
            else:
                require(item.is_file())
                paths.add(item.relative_to(root).as_posix())

    collect(root)
    require({"database.dump", "inventory.json"} <= paths)
    require((root / "database.dump").stat().st_size > 0)
    meta = json.loads((root / "inventory.json").read_text("utf8"))
    keys, sources = meta["objects"], meta["sources"]
    require(isinstance(keys, list) and isinstance(sources, list))
    require(keys and len(set(keys)) == len(keys))
    for name in keys:
        valid_object(name)
    require(paths == set(keys) | {"database.dump", "inventory.json"})
    data = {name: fingerprint(root / name) for name in sorted(paths)}
    seen, plans, deliveries = set(), set(), set()
    for row in sources:
        owner, item = row["project"], row["source"]
        require((owner, item) not in seen)
        seen.add((owner, item))
        require(SHA.fullmatch(row["original"]) and SHA.fullmatch(row["preview"]))
        shared = uuid.UUID(hex=row["original"][:32])
        prefix = f"{PLANS}/{owner}/"
        preview = prefix + item + "/preview"
        originals = {prefix + str(shared) + "/original", prefix + item + "/original"} & data.keys()
        require(originals and preview in data)
        for name in originals | {preview}:
            part = "preview" if name == preview else "original"
            require(data[name][0] == row[part] and 0 < data[name][1] <= 5 * 1024 * 1024)
            plans.add(name)
    require(plans == {k for k in keys if k.startswith(PLANS + "/")})
    for name in keys:
        if not name.endswith("/manifest.json"):
            continue
        require(data[name][1] <= 256 * 1024)
        entries = json.loads((root / name).read_text("utf8"))
        require(isinstance(entries, list))
        for entry in entries:
            # Same contract as acs_designer_workspace._entries, without importing
            # any application dependencies or requiring cloud credentials.
            require(FILE.fullmatch(entry["file_id"]) and type(entry["size"]) is int
                    and 0 <= entry["size"] <= 40 * 1024 * 1024
                    and isinstance(entry.get("filename"), str) and entry["filename"]
                    and isinstance(entry.get("media_type"), str)
                    and SHA.fullmatch(entry["sha256"]))
            path = name.rsplit("/", 1)[0] + "/" + entry["file_id"]
            require(path not in deliveries and data[path] == (entry["sha256"], entry["size"]))
            deliveries.add(path)
    payloads = {k for k in keys if FILE.fullmatch(k.rsplit("/", 1)[-1])
                and k.rsplit("/", 1)[-1] not in PRIVATE}
    require(deliveries == payloads)
    encoded = json.dumps([FORMAT, data], separators=(",", ":"), sort_keys=True).encode("utf8")
    return hashlib.sha256(encoded).hexdigest(), sorted(paths)


def stage(source, destination, expected=None):
    """Copy to an entirely new private folder, re-read it, return digest and count."""
    require(not source.is_symlink() and not destination.is_symlink())
    source = source.resolve(strict=True)
    destination = destination.resolve()
    require(not destination.is_relative_to(source) and not destination.exists())
    digest, paths = inventory(source)
    require(expected is None or (SHA.fullmatch(expected) and digest == expected))
    destination.mkdir(mode=0o700)
    try:
        for key in paths:
            target = destination / key
            target.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
            with (source / key).open("rb") as incoming, target.open("xb") as outgoing:
                os.fchmod(outgoing.fileno(), 0o600)
                shutil.copyfileobj(incoming, outgoing)
        require(inventory(destination) == (digest, paths))
    except BaseException:
        shutil.rmtree(destination)
        raise
    return digest, len(paths) - 2


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=["seal", "restore"])
    p.add_argument("source", type=Path)
    p.add_argument("destination", type=Path)
    p.add_argument("--digest")
    args = p.parse_args(argv)
    if (args.mode == "restore") != (args.digest is not None):
        p.error("--digest is required only for restore")
    try:
        digest, count = stage(args.source, args.destination, args.digest)
    except (OSError, ValueError, KeyError, TypeError, AttributeError, RecursionError):
        print("Recovery stopped. Check the export, inventory, digest and fresh destination.", file=sys.stderr)
        return 1
    print(f"Verified {count} storage objects and database dump. SHA-256 {digest}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
