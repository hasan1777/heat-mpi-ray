# Fault test: kill one worker in the middle of a run

Script: `benchmarks/fault_test.sh`. Raw output: `docs/fault_test_output.txt`.
Setup: n = 1024, 3000 steps, 8 workers, 4 containers on Hassan's laptop. About 10 s after the start, one worker process is killed with `kill -9`. Each system was tested **once**.

## What happened
| | Ray (8 actors) | MPI (8 ranks) |
|---|---|---|
| Killed | actor process, pid 3075 | rank 2, pid 35 on node1 |
| What we saw | the driver stopped with `ray.exceptions.ActorDiedError: The actor died unexpectedly before finishing this task` | `mpirun noticed that process rank 2 ... exited on signal 9 (Killed)`; the whole job was aborted |
| Exit code | 1 | 137 (128 + 9, killed by signal 9) |
| Result file | not written | not written |
| Run finished? | No | No |

## What this means
- In both systems the run did **not** continue and no result was produced: our programs have no recovery.
- The difference is how the failure shows up. Ray reported a Python exception, `ActorDiedError`, naming the dead actor, so a program could catch it. MPI terminated every rank at once.
- We did **not** test whether Ray can recover. Our `heat_ray.py` creates actors without restarts and does not catch the error. Recovering would also need the lost strip's data, which only the dead actor held, so we would need checkpoints. We did not build or test this.

## Limits of this test
- One run per system, one kill point, one machine.
- The kill was `kill -9` of one process, not a machine or network failure.
- Ray ran inside one container (node0), so this does not show how Ray handles losing a whole node.
