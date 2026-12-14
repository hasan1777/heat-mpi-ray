"""Compare the Ray result with the serial result.

    python3 tests/test_ray.py 1024      (run heat_serial.py and heat_ray.py with the same --n and --steps first)
"""
import sys

import numpy as np

n = int(sys.argv[1]) if len(sys.argv) > 1 else 1024
try:
    s = np.load(f"results/serial_{n}.npy")
    r = np.load(f"results/ray_{n}.npy")
except FileNotFoundError as e:
    print("SKIP: missing file:", e.filename)
    sys.exit(2)
d = float(np.abs(s - r).max())
print(f"max |serial - ray| = {d:.3e}   tolerance = 1e-12")
print("PASS" if d <= 1e-12 else "FAIL")
sys.exit(0 if d <= 1e-12 else 1)
