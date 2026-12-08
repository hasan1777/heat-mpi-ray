"""Serial result == distributed result. Prints PASS / FAIL.

    python3 tests/test_correctness.py [n]

Expects results/serial_<n>.npy (from src/serial) and results/dist_<n>.npy
(from src/distributed). Missing file -> SKIP (the distributed version is not written yet).
"""
import os
import sys

import numpy as np

TOL = 1e-12
n = int(sys.argv[1]) if len(sys.argv) > 1 else 256
a, b = f"results/serial_{n}.npy", f"results/dist_{n}.npy"
for f in (a, b):
    if not os.path.exists(f):
        print(f"SKIP: {f} not found")
        sys.exit(2)
d = float(np.max(np.abs(np.load(a) - np.load(b))))
print(f"max |serial - distributed| = {d:.3e}   tolerance = {TOL:g}")
print("PASS" if d <= TOL else "FAIL")
sys.exit(0 if d <= TOL else 1)
