## Failure: all 6 ranks hang forever in the first halo exchange (no error, cluster healthy)

- **Symptom**: `heat_mpi_naive.py --n 1024` on 6 ranks (3 nodes) never finishes; the 40 s timeout kills it (`exit code: 124`). No error message. The last line printed by every rank is `rank r step 0: entering Send`; no rank ever prints `entering Recv`. With `--n 256` the same code finishes normally (`exit code: 0`). Full output: `docs/evidence_failure.txt`, raw log: `docs/failure_run_n1024.log`.
- **Hypotheses**:
  1. A container or the network is down.
  2. One rank crashed and the others wait for it.
  3. `Send` blocks because the message is bigger than the MPI eager limit, and every rank calls `Send` before any `Recv`, so nobody receives.
- **Tests**:
  1. `docker compose ps` while stuck: node0, node1, node2 are all `Up`/healthy -> refuted.
  2. `ps` on each node while stuck: all 6 python processes are alive (`Rl`, ~98% CPU, busy-waiting inside MPI), and there is no traceback -> refuted.
  3. Row size = 1024 x 8 = 8192 bytes, `btl_vader_eager_limit` = 4096 (`ompi_info`), so the `Send` cannot complete without a matching `Recv`. For `n=256` the row is 2048 bytes < 4096 and it works. Raising the limit (`--mca btl_vader_eager_limit 65536 --mca btl_tcp_eager_limit 65536`) makes `n=1024` finish (`total heat=6553600.000000`, `exit: 0`) -> confirmed.
- **Root cause**: in `heat_mpi_naive.py` every rank does `Send` first and `Recv` after. Above the eager limit `Send` waits for the matching `Recv`, but every rank is stuck in its own `Send` -> deadlock. It works on small grids only because small messages are buffered.
- **Fix**: replace the Send-then-Recv pairs by `comm.Sendrecv`, which does both in one call (commit 91a18b3, `src/distributed/heat_mpi.py`). Raising the eager limit is NOT the fix: it only hides the symptom, because a bigger grid brings the hang back.
- **Verification**: `mpirun --hostfile hostfile -n 6 python3 src/distributed/heat_mpi.py --n 1024 --steps 500` finishes in 3.8 s, and `python3 tests/test_correctness.py 1024` prints `max |serial - distributed| = 0.000e+00` and `PASS`.
- **Origin and AI use**: we wrote the Send-then-Recv version on purpose (`heat_mpi_naive.py`) to reproduce this known halo-exchange pitfall with measurements; we did not hit it by accident. We asked an AI assistant (Claude) for the reproduction script and the evidence-collection commands; we ran them ourselves on the cluster and wrote the conclusions from the outputs above. The AI suggested raising the eager limit as a check; we tested it and concluded it hides the symptom and is not a fix.
