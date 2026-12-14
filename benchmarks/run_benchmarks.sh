#!/usr/bin/env bash
# 1, 2, 4, 6, 8 workers x 3 runs  ->  benchmarks/results.csv   (run inside node0)
set -u
cd "$(dirname "$0")/.."
N=${N:-1024}; STEPS=${STEPS:-500}
SCRIPT=src/distributed/heat_mpi.py
[ -f "$SCRIPT" ] || { echo "SKIP: $SCRIPT not written yet"; exit 2; }
echo "workers,run,time_s" > benchmarks/results.csv
for W in 1 2 4 6 8; do
  for R in 1 2 3; do
    T=$(mpirun --hostfile hostfile -n $W python3 $SCRIPT --n $N --steps $STEPS --time-only | grep -oE "time=[0-9.]+" | cut -d= -f2)
    echo "$W,$R,$T" | tee -a benchmarks/results.csv
  done
done
