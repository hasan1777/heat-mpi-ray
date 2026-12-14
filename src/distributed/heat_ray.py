"""Ray version: 2D heat diffusion, one actor per strip of rows.

    python3 src/distributed/heat_ray.py --n 1024 --steps 500 --workers 8

Same maths as heat_serial.py and heat_mpi.py. Instead of MPI Sendrecv, the driver
asks every actor for its boundary rows and hands them to the neighbours (ObjectRefs).
"""
import argparse
import os
import time

import numpy as np
import ray

p = argparse.ArgumentParser()
p.add_argument("--n", type=int, default=256)
p.add_argument("--steps", type=int, default=200)
p.add_argument("--workers", type=int, default=4)
p.add_argument("--alpha", type=float, default=0.2)
p.add_argument("--out", default=None, help="default results/ray_<n>.npy")
args = p.parse_args()


@ray.remote
class Strip:
    def __init__(self, start, nloc, n, alpha, is_first, is_last):
        self.nloc, self.alpha = nloc, alpha
        self.local = np.zeros((nloc + 2, n))  # [top halo] + nloc real rows + [bottom halo]
        # hot square (value 100), only the rows that fall inside THIS strip
        a, b = n // 2 - n // 8, n // 2 + n // 8
        lo, hi = max(a, start), min(b, start + nloc)
        if lo < hi:
            self.local[1 + lo - start:1 + hi - start, a:b] = 100.0
        # rows to update: the global top and bottom edge rows never change
        self.i0 = 2 if is_first else 1
        self.i1 = nloc if is_last else nloc + 1

    def first_row(self):
        return self.local[1].copy()  # goes UP to the strip above

    def last_row(self):
        return self.local[self.nloc].copy()  # goes DOWN to the strip below

    def step(self, top_halo, bottom_halo):
        # top_halo / bottom_halo are numpy rows, or None when there is no neighbour.
        if top_halo is not None:
            self.local[0] = top_halo
        if bottom_halo is not None:
            self.local[self.nloc + 1] = bottom_halo
        i0, i1, alpha, u = self.i0, self.i1, self.alpha, self.local
        new = u.copy()  # compute from the OLD values, like heat_mpi.py
        new[i0:i1, 1:-1] = u[i0:i1, 1:-1] + alpha * (
            u[i0 - 1:i1 - 1, 1:-1] + u[i0 + 1:i1 + 1, 1:-1]
            + u[i0:i1, :-2] + u[i0:i1, 2:] - 4.0 * u[i0:i1, 1:-1]
        )
        self.local = new

    def block(self):
        return self.local[1:self.nloc + 1].copy()


n, W = args.n, args.workers
ray.init(include_dashboard=False, log_to_driver=False)

# split the rows like heat_mpi.py does
base, extra = divmod(n, W)
actors, start = [], 0
for r in range(W):
    nloc = base + (1 if r < extra else 0)
    actors.append(Strip.remote(start, nloc, n, args.alpha, r == 0, r == W - 1))
    start += nloc
ray.get([a.first_row.remote() for a in actors])  # wait until all actors are alive

t0 = time.time()
for _ in range(args.steps):
    firsts = [a.first_row.remote() for a in actors]  # first row of every strip
    lasts = [a.last_row.remote() for a in actors]    # last row of every strip
    calls = []
    for i, a in enumerate(actors):
        top = lasts[i - 1] if i > 0 else None
        bottom = firsts[i + 1] if i < len(actors) - 1 else None
        calls.append(a.step.remote(top, bottom))
    ray.get(calls)  # ONE ray.get per time step = the barrier
dt = time.time() - t0

u = np.vstack(ray.get([a.block.remote() for a in actors]))
out = args.out or os.path.join("results", f"ray_{n}.npy")
os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
np.save(out, u)
print(f"ray n={n} steps={args.steps} workers={W} time={dt:.3f} s")
print("wrote", out)
