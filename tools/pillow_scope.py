"""Expiry and release checks for the server-only CVE-2026-137940 exception.

CI invokes this only after verifying the built image. A nonzero exit selects
the normal unfiltered scan. The weekly audit always scans the original pins.
"""
from datetime import datetime, timezone
import json
from pathlib import Path
import urllib.request

EXPIRES = datetime(2027, 1, 15, tzinfo=timezone.utc)


def eligible(now, requirements, release):
    pins = [line.split()[0] for line in requirements.splitlines()
            if line.lower().startswith("pillow==")]
    if now >= EXPIRES or pins != ["pillow==13.0.0"]:
        return False
    if release["info"]["version"] != "13.0.0":
        return False
    return any(
        item["id"] == "GHSA-rr9w-vmjp-9cg9"
        and "CVE-2026-137940" in item["aliases"]
        and item["fixed_in"] == []
        and item["withdrawn"] is None
        for item in release["vulnerabilities"]
    )


if __name__ == "__main__":
    with urllib.request.urlopen("https://pypi.org/pypi/pillow/json", timeout=15) as response:
        latest = json.load(response)
    locked = Path("requirements.txt").read_text(encoding="utf-8")
    raise SystemExit(0 if eligible(datetime.now(timezone.utc), locked, latest) else 1)
