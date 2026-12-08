"""results.csv -> median table (markdown) + docs/speedup.png.   python3 benchmarks/make_speedup.py"""
import csv
import statistics as st
from collections import defaultdict

t = defaultdict(list)
with open("benchmarks/results.csv") as f:
    for r in csv.DictReader(f):
        t[int(r["workers"])].append(float(r["time_s"]))
W = sorted(t)
med = {w: st.median(t[w]) for w in W}
base = med[W[0]]
print("| workers | median time (s) | speedup | efficiency |")
print("|---|---|---|---|")
for w in W:
    s = base / med[w]
    print(f"| {w} | {med[w]:.3f} | {s:.2f}x | {s / w * 100:.0f}% |")

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
except ImportError:
    raise SystemExit("matplotlib missing: pip install --user --break-system-packages matplotlib")
sp = [base / med[w] for w in W]
plt.figure(figsize=(6, 4))
plt.plot(W, W, "--", color="gray", label="ideal")
plt.plot(W, sp, "o-", label="measured (MPI, 1D halo exchange)")
plt.xlabel("workers (MPI ranks)")
plt.ylabel("speedup = T(1) / T(N)")
plt.title("Heat diffusion 1024x1024, 500 steps")
plt.xticks(W)
plt.grid(alpha=0.3)
plt.legend()
plt.tight_layout()
plt.savefig("docs/speedup.png", dpi=150)
print("wrote docs/speedup.png")
