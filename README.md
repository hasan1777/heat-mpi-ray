# Heat diffusion on a 4-node cluster: MPI vs Ray
We simulate heat spreading over a 1024x1024 plate with MPI and with Ray on 4 Docker nodes; MPI reached a **1.80x speedup (6.42 s to 3.56 s, median of 3 runs)** and was faster than Ray in every case we measured.

## Team
SCx61 Distributed Computing, BFCAI Benha University, Fall 2026. Supervisor: Eng. Nourhan Sabir.

| Name | GitHub | Part |
|---|---|---|
| Hassan Ali | [hasan1777](https://github.com/hasan1777) | Cluster, serial and MPI code, integration |
| Malak Emad Hassan | [malak775-0](https://github.com/malak775-0) | Ray version and its test |
| Nedaa Nader Abdullah | [nedaanaderv](https://github.com/nedaanaderv) | Speedup chart and scaling analysis |
| Mustafa Sameh Salem | [mustafasaaam](https://github.com/mustafasaaam) | Benchmarking, architecture diagram and README text |
| Mostafa Adel Abdelfattah | [mostafaadelabdulfattah-max](https://github.com/mostafaadelabdulfattah-max) | Web console |
| Mahmoud Radi El-Gamal | [MahmoudElgamal77](https://github.com/MahmoudElgamal77) | Clone test, demo video |

Details per member: [CONTRIBUTIONS.md](CONTRIBUTIONS.md) and `docs/members/`.

## Demo
Video: https://drive.google.com/file/d/1bJ-lu8ekS6h1KtJF8RvQcGyJdZOuOEib/view?usp=sharing

[Project post on LinkedIn](https://lnkd.in/p/dDb59k-s)

## The problem
Simulating how heat spreads over a plate needs millions of cell updates per step. One process is too slow for large grids. Splitting the grid forces neighbours to exchange boundary rows every step, which adds communication overhead.
At every step each inner cell is updated with `u += alpha * (up + down + left + right - 4u)` (alpha = 0.2). The boundary stays at 0 and a hot square (100) starts in the middle.

## Architecture
![architecture](docs/architecture.jpeg)

- 4 Docker containers (node0 to node3) on one laptop, 2 MPI slots each, so 8 ranks.
- **MPI uses 1D row strips on a 2D grid.** Each rank owns consecutive rows spanning all columns. Neighbours exchange halo rows with `Sendrecv` on `MPI.COMM_WORLD` at each step. Rank 0 gathers the result unless `--time-only` is set.
- The implementation does not use 2D blocks or `Comm.Split`.
- Ray: one actor per strip. A driver collects edge rows and passes them to the neighbours, with one `ray.get` per step.
- Ray runs as one local instance inside node0; it is not spread over the four nodes.
- More detail: [docs/readme_sections.md](docs/readme_sections.md).

## Quick start
```bash
git clone https://github.com/hasan1777/heat-mpi-ray.git && cd heat-mpi-ray
docker compose up -d --build
make run        # serial baseline
make test       # serial == MPI (PASS/FAIL)
make bench
docker compose down
```
MPI on 8 ranks: `docker exec -u student -w /home/student/work node0 mpirun --hostfile hostfile -n 8 python3 src/distributed/heat_mpi.py --n 1024 --steps 500`

## Results

### 1024 × 1024 — MPI and Ray

500 steps, median of 3 runs, measured on Hassan's laptop (WSL2). All four containers share that one laptop.

| workers | MPI (s) | speedup | efficiency | Ray (s) | Ray vs MPI |
|---|---|---|---|---|---|
| 1 | 6.422 | 1.00x | 100% | 8.027 | 1.25x slower |
| 2 | 6.146 | 1.04x | 52% | 6.712 | 1.09x slower |
| 4 | 4.014 | 1.60x | 40% | 5.788 | 1.44x slower |
| 6 | 3.561 | 1.80x | 30% | not measured | |
| 8 | 4.135 | 1.55x | 19% | 6.945 | 1.68x slower |

![speedup](docs/speedup.png)

Control experiment: 8 serial runs started together each took about 59 s, against 8.584 s for one alone. The machine gives almost no real parallel capacity, which limits every speedup above. Full analysis: [docs/scaling_analysis.md](docs/scaling_analysis.md) and [docs/mpi_vs_ray.md](docs/mpi_vs_ray.md).

<a id="mpi-4096"></a>

### 4096 × 4096 — MPI

This earlier experiment used three Docker containers on one laptop and 100 steps. Each time is the median of [three runs](benchmarks/results_4096.csv). Speedup uses the one-rank MPI time for this grid. Efficiency is speedup divided by the number of ranks.

| MPI ranks | Median time (s) | Speedup | Efficiency |
|---:|---:|---:|---:|
| 1 | 29.451 | 1.00× | 100% |
| 2 | 24.914 | 1.18× | 59% |
| 4 | 24.862 | 1.18× | 30% |
| 6 | 22.380 | 1.32× | 22% |

Six ranks cut the median time from 29.451 s to 22.380 s, a modest **1.32× speedup**. In a separate [20-step control experiment](https://github.com/hasan1777/heat-mpi-ray/blob/14a5ceefd46ee0332108b18899f2cdbe7500ded0/docs/scaling_analysis.md), a serial run took 6.354 s alone. Six simultaneous serial runs took 29.9–32.3 s each, even without MPI. This points to competition for shared hardware. Memory bandwidth is a likely constraint because each step reads and writes large arrays, but the experiment did not isolate it from CPU or virtualization limits.

The container count and step count also changed between experiments, so the difference in speedup cannot be attributed to grid size alone.

## Correctness
Both the MPI and the Ray version give exactly the serial grid: `max |serial - distributed| = 0.000e+00`. Checked by `tests/test_correctness.py` (MPI) and `tests/test_ray.py` (Ray, 1, 4 and 8 workers).

## What broke and how we fixed it
- A first MPI version called `Send` before `Recv` on every rank. It hung at n = 1024 (a row is 8192 bytes, above the 4096-byte eager limit) and worked at n = 256.
- Fix: `Sendrecv`, which pairs the send and receive. The naive version is kept in `src/distributed/heat_mpi_naive.py`.
- Seen on an earlier 6-rank setup. Evidence: [docs/FAILURE_LOG.md](docs/FAILURE_LOG.md).
- A VirtualBox attempt hung at 6 and 8 ranks; those numbers are not used (see `docs/scaling_analysis.md`).

## Limitations and next steps
- The four "nodes" are containers on one laptop, sharing CPU and memory. Distribution gave at most 1.80x.
- Only 3 runs per point, so small differences are not reliable.
- Ray was not run across several nodes, and we did not test what Ray does when a worker is killed.
- The results do not predict behaviour on a real multi-node cluster.

## Tech stack
Python 3.11.2, Docker Compose, Open MPI 4.1.4, mpi4py 3.1.4, Ray 2.60.0, NumPy 1.24.2.

## Acknowledgements
SCx61 Distributed Computing, Faculty of Computers and AI, Benha University; instructor and TA Eng. Nourhan Sabir. AI assistance (Claude) was used and is disclosed in commit messages and in `docs/members/`.
