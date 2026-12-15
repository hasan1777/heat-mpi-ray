## Problem
We simulate 2D heat diffusion on an n x n grid. At every time step each inner cell is updated with
`u += alpha * (up + down + left + right - 4u)` (alpha = 0.2). The boundary stays at 0, and a hot square
(value 100) starts in the middle of the grid. The serial, MPI and Ray versions all use the same update.

## MPI design
- The grid is split into strips of consecutive rows, one strip per MPI rank (8 ranks: 4 Docker containers x 2 slots).
- Every rank keeps its rows plus two halo rows, which are copies of the neighbour's border rows.
- At each step neighbouring ranks swap these rows with `Sendrecv`; ranks at the edges use `MPI.PROC_NULL`.
- Each rank then updates its own rows (the global top and bottom rows are never updated).
- At the end rank 0 gathers all strips into the full grid and saves it.

## Ray design
- One Ray actor owns one strip of rows.
- At each step the driver asks every actor for its first and last row, hands the neighbours' rows to `step(top, bottom)` as object references, and then waits for all actors with a single `ray.get`.
- The Ray version runs in one local Ray instance inside one container (node0); it is not spread over the four nodes.

## Correctness
Both the MPI and the Ray version give exactly the same grid as the serial version
(`max |serial - distributed| = 0.000e+00`). This is checked by `tests/test_correctness.py` and `tests/test_ray.py`.

## Deadlock demo
`src/distributed/heat_mpi_naive.py` is a first version in which every rank calls `Send` before `Recv`.
It hung with n=1024 (a row is 8192 bytes, above the 4096-byte eager limit of the MPI transport) and worked with n=256.
This was observed on an earlier 6-rank setup; details are in `docs/FAILURE_LOG.md`.

## Limitations
- The four "nodes" are containers on one laptop, so they share the same CPU and memory. Speedup is limited by this (see `docs/scaling_analysis.md`).
- Each point of the benchmarks is the median of only 3 runs, so small differences are not reliable.
- The benchmarks were measured on one machine and do not predict behaviour on a real multi-node cluster.
