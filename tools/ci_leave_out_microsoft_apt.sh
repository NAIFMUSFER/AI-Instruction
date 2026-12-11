#!/usr/bin/env bash
# GitHub's Ubuntu runner lists Microsoft's package source in /etc/apt/sources.list.d.
# Nothing the CI jobs install comes from it (Poppler, PostgreSQL and the browser's
# libraries are Ubuntu packages). When that source answers 403, apt-get update stops
# with "no longer signed" and the whole job fails before any test runs.
#
# This moves that one source aside. The Ubuntu sources, their keyring and apt's own
# signature, freshness and package-hash checks are left exactly as they are.
set -euo pipefail

if [ "${GITHUB_ACTIONS:-}" != "true" ]; then
  echo "Runs only on the GitHub runner." >&2
  exit 1
fi

shopt -s nullglob
for source in /etc/apt/sources.list.d/*.list /etc/apt/sources.list.d/*.sources; do
  if grep -qs 'packages\.microsoft\.com' "$source"; then
    sudo mv -- "$source" "$source.acs-left-out"
    echo "Left out the Microsoft package source: $source"
  fi
done
