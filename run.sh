#!/bin/bash
# Used by the scheduler. Runs from the project folder; log lines go to logs/report.log
# (rotated at 100 KB). Anything else printed (normally nothing) goes to logs/last-run.txt.
cd "$(dirname "$0")" || exit 1
mkdir -p logs
.venv/bin/python -m mr_crab --config config.toml --log logs/report.log "$@" > logs/last-run.txt 2>&1
