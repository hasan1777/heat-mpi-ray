# Scaling analysis (MPI, 1D halo exchange)

## Setup
- Problem: 1024x1024 grid, 500 steps, alpha = 0.2
- Machine: Hassan's laptop, WSL2; `nproc` = 16, 3.6 GiB RAM visible to WSL
- Cluster: 4 Docker containers (node0..node3), 2 MPI slots each, Open MPI 4.1.4
- Method: 3 runs per worker count; the table uses the median
- Mustafa Sameh Salem handled benchmarking on Hassan’s laptop. Nedaa Nader Abdullah prepared the chart and analysed the results.

## Results (MPI)
| workers | median time (s) | speedup | efficiency | min / max (s) |
|---|---|---|---|---|
| 1 | 6.422 | 1.00x | 100% | 6.01 / 6.50 |
| 2 | 6.146 | 1.04x | 52% | 4.85 / 6.92 |
| 4 | 4.014 | 1.60x | 40% | 3.77 / 4.60 |
| 6 | 3.561 | 1.80x | 30% | 3.34 / 3.65 |
| 8 | 4.135 | 1.55x | 19% | 3.25 / 4.69 |

![speedup](speedup.png)

## Control experiment
Eight serial runs (n=1024, 500 steps) started at the same time each took about 58.5-59.6 s, while one serial run alone took 8.584 s. Each run became about 6.9x slower, so the total throughput only grew about 1.16x. This means the machine gives almost no real parallel capacity, even though `nproc` reports 16.

## Discussion
- The best speedup is 1.80x at 6 workers. At 8 workers it drops to 1.55x.
- Speedup is far from ideal. A likely reason is the control result: all four containers share one laptop and its memory. Communication cost (halo exchange) adds to it. We did not measure which of the two matters more.
- With only 3 runs per point, small differences are not reliable. For example 2 workers ranged from 4.85 s to 6.92 s, and 8 workers from 3.25 s to 4.69 s.
- The numbers are specific to this machine and do not say how the program would scale on a real multi-node cluster.

## Failed attempt on VirtualBox
We first tried the benchmark inside a Kali VM on VirtualBox (4 vCPU, 3.8 GiB). It worked for 1, 2 and 4 workers, but runs with 6 and 8 workers hung. Name resolution between containers worked (`hostname` ran on 6 ranks) and RAM/swap were fine, so we suspect the container-to-container network inside the VM; we did not find the exact cause. Those numbers are not used.
