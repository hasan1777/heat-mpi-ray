"""NAIVE halo exchange (Send then Recv). Kept ONLY to reproduce the deadlock in docs/FAILURE_LOG.md.

MPI version: 2D heat diffusion, the grid split into row strips (1D decomposition).

    mpirun --hostfile hostfile -n 6 python3 src/distributed/heat_mpi_naive.py --n 1024 --steps 500

Each rank owns a strip of rows plus 2 "halo" rows (copies of its neighbours' boundary
rows). Every step: (1) swap halo rows with the rank above and below (Sendrecv),
(2) update the strip with the SAME formula as the serial version.
The cell operations are identical to heat_serial.py, so the result should match
the serial one exactly (difference 0.0).
"""
import argparse
import os
import time

import numpy as np
from mpi4py import MPI

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=256)
p.add_argument("--steps", type=int, default=200)
p.add_argument("--alpha", type=float, default=0.2)
p.add_argument("--out", default=None, help="default results/dist_<n>.npy")
p.add_argument("--time-only", action="store_true", help="skip gather/save (for benchmarks)")
args = p.parse_args()

comm = MPI.COMM_WORLD
rank, size = comm.Get_rank(), comm.Get_size()
n, alpha = args.n, args.alpha

# rows of this rank: global rows [start, start + nloc)
base, extra = divmod(n, size)
nloc = base + (1 if rank < extra else 0)
start = rank * base + min(rank, extra)

# local array = [top halo] + nloc real rows + [bottom halo]
local = np.zeros((nloc + 2, n))
a, b = n // 2 - n // 8, n // 2 + n // 8          # hot square, same as heat_serial.py
lo, hi = max(a, start), min(b, start + nloc)
if lo < hi:
    local[1 + lo - start:1 + hi - start, a:b] = 100.0

up = rank - 1 if rank > 0 else MPI.PROC_NULL
down = rank + 1 if rank < size - 1 else MPI.PROC_NULL
# update only rows that are not on the global top/bottom edge
i0 = 2 if rank == 0 else 1
i1 = nloc if rank == size - 1 else nloc + 1

comm.Barrier()
t0 = MPI.Wtime()
for step in range(args.steps):
    # NAIVE exchange: everybody Sends first, then Receives (this is the version that can hang)
    if step < 2:
        print(f"rank {rank} step {step}: entering Send", flush=True)
    if up != MPI.PROC_NULL:
        comm.Send(local[1], dest=up, tag=0)
    if down != MPI.PROC_NULL:
        comm.Send(local[nloc], dest=down, tag=1)
    if step < 2:
        print(f"rank {rank} step {step}: entering Recv", flush=True)
    if down != MPI.PROC_NULL:
        comm.Recv(local[nloc + 1], source=down, tag=0)
    if up != MPI.PROC_NULL:
        comm.Recv(local[0], source=up, tag=1)
    if step < 2:
        print(f"rank {rank} step {step}: done", flush=True)
    new = local.copy()
    new[i0:i1, 1:-1] = local[i0:i1, 1:-1] + alpha * (
        local[i0 - 1:i1 - 1, 1:-1] + local[i0 + 1:i1 + 1, 1:-1]
        + local[i0:i1, :-2] + local[i0:i1, 2:] - 4.0 * local[i0:i1, 1:-1]
    )
    local = new
comm.Barrier()
dt = comm.reduce(MPI.Wtime() - t0, op=MPI.MAX, root=0)

if args.time_only:
    if rank == 0:
        print(f"mpi n={n} steps={args.steps} ranks={size} time={dt:.3f} s")
else:
    parts = comm.gather(local[1:nloc + 1].copy(), root=0)
    if rank == 0:
        u = np.vstack(parts)
        out = args.out or os.path.join("results", f"dist_{n}.npy")
        os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
        np.save(out, u)
        print(f"mpi n={n} steps={args.steps} ranks={size} alpha={alpha}")
        print(f"total heat={u.sum():.6f}  max={u.max():.6f}  time={dt:.3f} s")
        print("wrote", out)
