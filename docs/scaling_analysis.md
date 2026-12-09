# Why the speedup stops (measured)

All 3 "nodes" are Docker containers on ONE laptop (Docker reports 16 CPUs, 3.6 GiB memory), so they share CPU and memory.

## Results
| Experiment | Result |
|---|---|
| Serial, 1024x1024, 500 steps, 3 runs | 6.499, 6.380, 5.492 s (median 6.380 s) |
| MPI 1/2/4/6 ranks, 1024x1024, 500 steps (median) | 7.474 / 4.589 / 3.745 / 3.355 s = speedup 1.00 / 1.63 / 2.00 / 2.23x |
| MPI 1/2/4/6 ranks, 4096x4096, 100 steps (median) | 29.451 / 24.914 / 24.862 / 22.380 s = speedup 1.00 / 1.18 / 1.18 / 1.32x (`benchmarks/results_4096.csv`) |

## Control experiment (no MPI at all)
The same serial program, started 1 time vs 6 times at once in node0:
- 4096x4096, 20 steps: alone 6.354 s; 6 at once 29.9-32.3 s each.
- 2048x2048, 80 steps: alone 4.693 s; 6 at once 23.1-23.6 s each.

Six processes finish in about 23.6 s, while running them one after the other would take 6 x 4.69 = 28.2 s. So this machine gives only about 1.2x total throughput for 6 parallel processes, even without any message passing.

## Conclusion
- A bigger grid did NOT improve the speedup (1.32x at 4096^2 vs 2.23x at 1024^2) although the halo messages are tiny (32 KB per step), so communication is not the main limit.
- The limit is the shared hardware. Most likely memory bandwidth (the NumPy stencil reads and writes a lot of memory), but we did not separate it from a CPU or virtualization limit.
- At 1024^2 each strip is small and probably fits in cache, which could explain the better speedup there (hypothesis, not tested).
- On separate physical machines we expect better scaling; we could not test that.
