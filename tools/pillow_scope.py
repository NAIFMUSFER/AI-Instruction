"""Expiry and release checks for the server-only CVE-2026-137940 exception.

CI invokes this only after verifying the built image. A nonzero exit selects
the normal unfiltered scan. The weekly audit always scans the original pins.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request

EXPIRES = datetime(2027, 1, 15, tzinfo=timezone.utc)
ADVISORY = "GHSA-rr9w-vmjp-9cg9"
CVE = "CVE-2026-137940"


def reviewed_pin(requirements):
    pins = [line.split()[0].lower() for line in requirements.splitlines()
            if line.strip().lower().startswith("pillow")]
    return pins == ["pillow==13.0.0"]


def eligible(now, requirements, release):
    if now >= EXPIRES or not reviewed_pin(requirements) or not isinstance(release, dict):
        return False
    info, items = release.get("info"), release.get("vulnerabilities")
    if (not isinstance(info, dict) or str(info.get("name")).lower() != "pillow"
            or info.get("version") != "13.0.0" or not isinstance(items, list)):
        return False
    matches = []
    for item in items:
        if not isinstance(item, dict) or not isinstance(item.get("aliases"), list):
            return False
        if item.get("id") in (ADVISORY, CVE) or CVE in item["aliases"] or ADVISORY in item["aliases"]:
            matches.append(item)
    # Never mask a second record reusing the same ID, even if the first matches.
    return (len(matches) == 1 and matches[0].get("id") == ADVISORY
            and CVE in matches[0]["aliases"] and matches[0].get("fixed_in") == []
            and "withdrawn" in matches[0] and matches[0]["withdrawn"] is None)


def reviewed_locks(root):
    locked = (root / "requirements.txt").read_bytes()
    if (not reviewed_pin((root / "requirements.in").read_text(encoding="utf-8"))
            or locked != (root / "requirements.lock").read_bytes()):
        return ""
    return locked.decode("utf-8")


if __name__ == "__main__":
    with urllib.request.urlopen("https://pypi.org/pypi/pillow/json", timeout=15) as response:
        latest = json.load(response)
    locked = reviewed_locks(Path(__file__).resolve().parents[1])
    raise SystemExit(0 if eligible(datetime.now(timezone.utc), locked, latest) else 1)
