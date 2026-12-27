#!/bin/bash
cd /home/user/wt/r1 && env -u ANTHROPIC_BASE_URL ACS_ENV=test TMPDIR=/home/user/wt/tmp PYTHONPATH=.:tests/remediation python3 -W ignore "$@" < /dev/null
