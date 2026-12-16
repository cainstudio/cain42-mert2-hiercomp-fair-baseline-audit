#!/bin/bash
# fresh seeds 401-420; refuses to start unless the frozen files are unchanged
set -e; cd "$(dirname "$0")"; sha256sum -c FROZEN.sha256 --quiet; F=${1:-401}; L=${2:-420}; R=$PWD/${3:-results}; mkdir -p $R
(cd hiercomp; [ -x hiercomp ] || gcc -O3 -o hiercomp hiercomp.c -lm; nice -n 12 ./hiercomp --seed-start $F --seed-end $L --prac-budget 40000 --test-budget 30000 --summary $R/hc_summary.jsonl --tasks $R/hc_tasks.jsonl > /dev/null)
(cd mert2; nice -n 12 python3 -B learned.py $F $L $R/learned.jsonl > $R/learned.log; nice -n 12 python3 -B baselines.py $F $L $R/baselines.jsonl > $R/baselines.log)
python3 -B analyze.py $R/learned.jsonl $R/baselines.jsonl $R/hc_tasks.jsonl $R/hc_summary.jsonl > $R/analysis.txt; date -u +%FT%TZ > $R/FINISHED_AT_UTC
