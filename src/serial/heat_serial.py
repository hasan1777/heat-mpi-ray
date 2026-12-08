"""Serial baseline: 2D heat diffusion (explicit finite differences), one process.

    python3 src/serial/heat_serial.py --n 1024 --steps 500

Grid n x n. Boundary cells stay at 0 (fixed temperature). A hot square (100)
sits in the middle at t = 0. Every step each inner cell moves toward the
average of its 4 neighbours:  u += alpha * (up + down + left + right - 4u).
alpha <= 0.25 keeps the scheme stable. Same input every run (no randomness).
"""
import argparse
import os
import time

import numpy as np


def initial_grid(n):
    u = np.zeros((n, n))
    a, b = n // 2 - n // 8, n // 2 + n // 8
    u[a:b, a:b] = 100.0
    return u


def step(u, alpha):
    new = u.copy()
    new[1:-1, 1:-1] = u[1:-1, 1:-1] + alpha * (
        u[:-2, 1:-1] + u[2:, 1:-1] + u[1:-1, :-2] + u[1:-1, 2:] - 4.0 * u[1:-1, 1:-1]
    )
    return new


def simulate(n, steps, alpha=0.2):
    u = initial_grid(n)
    for _ in range(steps):
        u = step(u, alpha)
    return u


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--n", type=int, default=256)
    p.add_argument("--steps", type=int, default=200)
    p.add_argument("--alpha", type=float, default=0.2)
    p.add_argument("--out", default=None, help="default results/serial_<n>.npy")
    args = p.parse_args()

    t0 = time.time()
    u = simulate(args.n, args.steps, args.alpha)
    dt = time.time() - t0

    out = args.out or os.path.join("results", f"serial_{args.n}.npy")
    os.makedirs(os.path.dirname(out) or ".", exist_ok=True)
    np.save(out, u)
    print(f"serial n={args.n} steps={args.steps} alpha={args.alpha}")
    print(f"total heat={u.sum():.6f}  max={u.max():.6f}  time={dt:.3f} s")
    print("wrote", out)
