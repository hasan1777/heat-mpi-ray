#!/usr/bin/env bash
# Fault test: kill ONE worker in the middle of a run and record what happens.
# Run from the repo root on the host:  bash benchmarks/fault_test.sh 2>&1 | tee docs/fault_test_output.txt
# Needs the cluster up (docker compose up -d).
set -u
N=1024; STEPS=3000; KILL_AFTER=10
X="docker exec -u student -w /home/student/work"

echo "=== FAULT TEST $(date) ==="
echo "n=$N steps=$STEPS, one worker is killed (kill -9) ${KILL_AFTER}s after the start"

echo
echo "##### 1) Ray: 8 actors, kill one actor process #####"
$X node0 bash -c "rm -f /tmp/f_ray.log; (python3 src/distributed/heat_ray.py --n $N --steps $STEPS --workers 8 > /tmp/f_ray.log 2>&1; echo \"EXIT CODE: \$?\" >> /tmp/f_ray.log) &" 
sleep "$KILL_AFTER"
echo "actor processes before the kill:"
$X node0 bash -c 'pgrep -af "ray::[S]trip" | head -3; echo "count: $(pgrep -f "ray::[S]trip" | wc -l)"'
VICTIM=$($X node0 bash -c 'pgrep -f "ray::[S]trip" | head -1')
echo "killing pid: ${VICTIM:-NONE FOUND}"
[ -n "${VICTIM:-}" ] && $X node0 kill -9 "$VICTIM"
for i in $(seq 1 60); do
  $X node0 grep -q "EXIT CODE" /tmp/f_ray.log 2>/dev/null && break
  sleep 2
done
echo "--- last lines of the Ray run ---"
$X node0 tail -n 12 /tmp/f_ray.log
$X node0 bash -c 'pkill -9 -f "heat_ray|ray::|raylet|gcs_server" 2>/dev/null; true'

echo
echo "##### 2) MPI: 8 ranks on 4 nodes, kill one rank on node1 #####"
$X node0 bash -c "rm -f /tmp/f_mpi.log; (mpirun --hostfile hostfile -n 8 python3 src/distributed/heat_mpi.py --n $N --steps $STEPS > /tmp/f_mpi.log 2>&1; echo \"EXIT CODE: \$?\" >> /tmp/f_mpi.log) &"
sleep "$KILL_AFTER"
VICTIM=$($X node1 bash -c 'pgrep -f "[h]eat_mpi.py" | head -1')
echo "killing rank pid on node1: ${VICTIM:-NONE FOUND}"
[ -n "${VICTIM:-}" ] && $X node1 kill -9 "$VICTIM"
for i in $(seq 1 60); do
  $X node0 grep -q "EXIT CODE" /tmp/f_mpi.log 2>/dev/null && break
  sleep 2
done
echo "--- last lines of the MPI run ---"
$X node0 tail -n 12 /tmp/f_mpi.log
for nd in node0 node1 node2 node3; do $X $nd bash -c 'pkill -9 -f "[h]eat_mpi.py" 2>/dev/null; true'; done
echo
echo "=== DONE ==="
