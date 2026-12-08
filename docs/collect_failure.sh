#!/usr/bin/env bash
cd ~/scx61-heat-mpi-ray
OUT=docs/evidence_failure.txt
EX="docker exec -u student -w /home/student/work node0"
{
echo "### 1. naive version, n=1024, 6 ranks (started in background; ps taken after 15 s)"
$EX bash -c 'timeout 40 mpirun --hostfile hostfile -n 6 --tag-output python3 src/distributed/heat_mpi_naive.py --n 1024 --steps 5 > docs/failure_run_n1024.log 2>&1' &
sleep 15
echo "### 2. cluster state while stuck"
docker compose ps
echo "### 3. rank processes while stuck"
for n in node0 node1 node2; do echo "-- $n"; docker exec $n ps -eo pid,pcpu,stat,args | grep heat_mpi_naive | grep -v grep | cut -c1-110; done
wait
echo "### 4. last line per rank"
for r in 0 1 2 3 4 5; do grep "^\[1,$r\]<stdout>" docs/failure_run_n1024.log | tail -1; done
echo "### 5. message size vs eager limit"
python3 -c "print('n=1024 row =', 1024*8, 'bytes;  n=256 row =', 256*8, 'bytes')"
$EX bash -c 'ompi_info --param btl vader --level 9 | grep btl_vader_eager_limit'
echo "### 6. raise the eager limit -> does it pass?"
$EX bash -c 'timeout 60 mpirun --hostfile hostfile -n 6 --mca btl_vader_eager_limit 65536 --mca btl_tcp_eager_limit 65536 python3 src/distributed/heat_mpi_naive.py --n 1024 --steps 5 2>&1 | grep -E "total heat|wrote"; echo "exit: ${PIPESTATUS[0]}"'
for n in node0 node1 node2; do docker exec $n pkill -f heat_mpi_naive; done
} 2>&1 | tee $OUT
