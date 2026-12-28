"""Keep the published walkthrough's path filter when CI triggers it after a push.

Only skip the matrix if a complete GitHub comparison with the preceding
CI-approved main push proves no matching changes. Never print private API responses.
"""
from fnmatch import fnmatchcase
import json
import os
from pathlib import Path
import re
import subprocess

WORKFLOW = Path(__file__).resolve().parents[2] / ".github/workflows/public-apartment-journey.yml"
SHA = re.compile("[0-9a-f]{40}")


def patterns():
    # Keep the source of truth in the PR workflow. No YAML package is installed
    # by the published verifier. Refuse unfamiliar syntax and run the full matrix.
    section = WORKFLOW.read_text().split("\n    paths:\n", 1)[1].split("\n  workflow_call:", 1)[0]
    lines = [re.fullmatch(r"      - '([a-zA-Z0-9_./*-]+)'", line) for line in section.splitlines()]
    if not lines or not all(lines):
        raise ValueError("UNRECOGNISED_WALKTHROUGH_FILTER")
    return [match[1] for match in lines]


def github(endpoint):
    response = subprocess.run(["gh", "api", f"repos/{os.environ['GITHUB_REPOSITORY']}/{endpoint}"],
                              check=True, timeout=20, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    return json.loads(response.stdout)


def needed(head, run_id, query=github):
    if not SHA.fullmatch(head):
        raise ValueError("INVALID_HEAD")
    runs = query("actions/workflows/ci.yml/runs?"
                 "branch=main&event=push&status=success&per_page=20")["workflow_runs"]
    previous = [run for run in runs if run["id"] < run_id and run["head_sha"] != head]
    if not previous:
        return True
    base = max(previous, key=lambda run: run["id"])["head_sha"]
    if not SHA.fullmatch(base):
        return True
    comparison = query(f"compare/{base}...{head}?per_page=1")
    files = comparison["files"]
    # GitHub's first page can contain at most 300 changed files.
    if comparison["status"] != "ahead" or not isinstance(files, list) or not 0 < len(files) < 300:
        return True
    filters = patterns()
    for file in files:
        names = [file["filename"]]
        if file["status"] == "renamed":
            names.append(file["previous_filename"])
        if any(fnmatchcase(name, pattern) for name in names for pattern in filters):
            return True
    return False


if __name__ == "__main__":
    try:
        check = needed(os.environ["ACS_VERIFY_EXPECT_SHA"], int(os.environ["CI_RUN_ID"]))
    except (OSError, subprocess.SubprocessError, KeyError, IndexError, TypeError, ValueError):
        print("::warning::No complete comparison available. Running the published walkthrough.")
        check = True
    with open(os.environ["GITHUB_OUTPUT"], "a", encoding="utf-8") as out:
        print(f"walkthrough={str(check).lower()}", file=out)
