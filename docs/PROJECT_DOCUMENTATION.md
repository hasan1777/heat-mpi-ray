# Heat Diffusion on a Cluster: MPI vs Ray — Project Documentation

SCx61 Distributed Computing · Faculty of Computers and AI, Benha University · Supervisor: Eng. Nourhan Sabir

This document describes the whole project: what it does, how it is built, how to run it, how it was tested and measured, what went wrong, and what its limits are. Every number in it comes from the measurements stored in this repository (`benchmarks/`, `docs/`). Short summary and team table: see [README.md](../README.md).

## Contents
1. [Overview](#1-overview)
2. [Repository layout](#2-repository-layout)
3. [Requirements](#3-requirements)
4. [Quick start](#4-quick-start)
5. [The problem and the numerical method](#5-the-problem-and-the-numerical-method)
6. [The implementations](#6-the-implementations)
7. [The cluster](#7-the-cluster)
8. [Correctness testing](#8-correctness-testing)
9. [Benchmarks and results](#9-benchmarks-and-results)
10. [Failure analysis: the Send/Recv deadlock](#10-failure-analysis-the-sendrecv-deadlock)
11. [Fault test: killing one worker](#11-fault-test-killing-one-worker)
12. [Web console](#12-web-console)
13. [Limitations](#13-limitations)
14. [Troubleshooting](#14-troubleshooting)
15. [Team, process and AI disclosure](#15-team-process-and-ai-disclosure)
16. [Glossary](#16-glossary)

---

## 1. Overview
We simulate how heat spreads over a square plate and run the same computation three ways:

| Version | File | Idea |
|---|---|---|
| Serial | `src/serial/heat_serial.py` | One process. The reference for correctness. |
| MPI | `src/distributed/heat_mpi.py` | The grid is cut into row strips, one per MPI rank. Neighbours swap boundary rows with `Sendrecv`. |
| Ray | `src/distributed/heat_ray.py` | One Ray actor per strip. A driver passes boundary rows between actors. |

The experiment runs on a cluster of four Docker containers (`node0`…`node3`, two MPI slots each, so 8 ranks), all on one laptop.

**Main findings (n = 1024, 500 steps, median of 3 runs):**
- MPI and Ray both reproduce the serial result exactly (maximum difference `0.000e+00`).
- The best MPI speedup is **1.80x at 6 ranks** (6.422 s → 3.561 s). With 8 ranks it is 1.55x.
- MPI was faster than Ray at every worker count we measured (Ray was 1.09x to 1.68x slower).
- Speedup is far from ideal, mainly because all containers share one laptop (see the control experiment in section 9.4).
- Killing one worker in the middle of a run stops the run in both MPI and Ray; neither program recovers (section 11).

## 2. Repository layout
```
.
├── README.md                 Project summary, team, results table
├── CONTRIBUTIONS.md          Who owns which part
├── Dockerfile                Image for every node (SSH, Open MPI, Python, NumPy, mpi4py, Ray)
├── docker-compose.yml        The 4-node cluster (project name: scx61-heat)
├── entrypoint.sh             Container start-up (fixes folder ownership, starts sshd)
├── hostfile                  node0..node3, slots=2 each  -> 8 ranks
├── Makefile                  up / run / test / bench / down
├── requirements.txt          Versions used in the image
├── src/
│   ├── serial/heat_serial.py
│   └── distributed/
│       ├── heat_mpi.py           MPI, Sendrecv halo exchange
│       ├── heat_mpi_naive.py     MPI, Send-before-Recv (deadlocks; kept as evidence)
│       └── heat_ray.py           Ray, one actor per strip
├── tests/
│   ├── test_correctness.py   serial == MPI
│   └── test_ray.py           serial == Ray
├── benchmarks/
│   ├── run_benchmarks.sh     MPI timing script (writes results.csv)
│   ├── make_speedup.py       median table + docs/speedup.png
│   ├── results.csv           official MPI timings
│   ├── ray_results.csv       official Ray timings
│   ├── results_4096.csv      older 4096x4096 timings (not used in the official analysis)
│   └── fault_test.sh         kill-one-worker experiment
├── webui/                    Local web console (console.py + static/)
├── docs/                     Analysis, evidence, diagrams, member notes
└── results/                  Output grids (.npy), not committed
```

## 3. Requirements
To reproduce everything you need:
- **Docker** with Compose (v2 `docker compose`, or v1 `docker-compose`).
- **Git**.
- **Python 3** on the host, only for the web console and the chart script (`matplotlib` for the chart).
- About 4 GB of free memory for the four containers.

Versions inside the cluster image: Open MPI 4.1.4, mpi4py 3.1.4, Python 3.11.2, NumPy 1.24.2, Ray 2.60.0.

> **Note:** the course cluster uses the same container names (`node0`…). Stop it first (`docker compose down` in the course folder) before starting this one.

## 4. Quick start
```bash
git clone https://github.com/hasan1777/heat-mpi-ray.git
cd heat-mpi-ray
docker compose up -d --build

# 1. check that MPI sees all nodes (expect node0..node3, two lines each)
docker exec -u student -w /home/student/work node0 mpirun --hostfile hostfile -n 8 hostname

# 2. serial run, then MPI run on 8 ranks, then the correctness test
docker exec -u student -w /home/student/work node0 python3 src/serial/heat_serial.py --n 1024 --steps 500
docker exec -u student -w /home/student/work node0 mpirun --hostfile hostfile -n 8 python3 src/distributed/heat_mpi.py --n 1024 --steps 500
docker exec -u student -w /home/student/work node0 python3 tests/test_correctness.py 1024

# 3. Ray run and its test
docker exec -u student -w /home/student/work node0 python3 src/distributed/heat_ray.py --n 1024 --steps 500 --workers 8
docker exec -u student -w /home/student/work node0 python3 tests/test_ray.py 1024

docker compose down
```
`make up`, `make run`, `make test`, `make bench`, `make down` do the same for the common steps (they need `make` on the host).

**Command-line options**

| Script | Options |
|---|---|
| `heat_serial.py` | `--n` (default 256), `--steps` (200), `--alpha` (0.2), `--out` |
| `heat_mpi.py` | `--n`, `--steps`, `--alpha`, `--out`, `--time-only` (skip gather and save; used for benchmarks) |
| `heat_ray.py` | `--n`, `--steps`, `--alpha`, `--workers` (default 4), `--out` |

Outputs are saved as `results/serial_<n>.npy`, `results/dist_<n>.npy`, `results/ray_<n>.npy`. Each run prints the total heat, the maximum, and the run time.

## 5. The problem and the numerical method
- The plate is an **n × n grid** of cells. Boundary cells stay fixed at 0.
- At the start a **hot square of value 100** sits in the middle: rows and columns from `n/2 − n/8` to `n/2 + n/8`.
- In every step each inner cell moves toward the average of its four neighbours:

```
u[i,j]  <-  u[i,j] + alpha * ( up + down + left + right - 4 * u[i,j] )        alpha = 0.2
```

- All new values are computed from the **old** values of the same step (the code copies the array first). This makes the result independent of the order of updates and lets the parallel versions match the serial one exactly.
- `alpha ≤ 0.25` keeps this explicit scheme stable. The input is the same on every run (no randomness).
- **Why it parallelises:** each cell needs only its neighbours. Cutting the grid into parts means only the boundary rows must be exchanged every step. That exchange is the communication cost that limits speedup.

## 6. The implementations

### 6.1 Serial (`heat_serial.py`)
One process applies the update to the whole grid for the requested number of steps. It is the baseline for the correctness tests.

### 6.2 MPI (`heat_mpi.py`)
**Decomposition (1D, row strips).** The `n` rows are divided as evenly as possible among the ranks (the first `n mod size` ranks get one extra row). Each rank holds its rows plus **two halo rows**: a copy of the last row of the rank above and the first row of the rank below.

```
Rank 0  rows 0 ...          <-- Sendrecv -->
Rank 1  rows ...            <-- Sendrecv -->
...
Rank 7  rows ... n-1
```

**Each step**
1. `Sendrecv`: send my first real row up while receiving the bottom halo from below.
2. `Sendrecv`: send my last real row down while receiving the top halo from above.
3. Update my own rows with the formula (from a copy of the old values).

**Edges.** The first and last rank have no neighbour on one side; they use `MPI.PROC_NULL`, so the call completes without error. The global top and bottom rows are never updated (they are the fixed boundary), which is why the first rank starts updating at local row 2 and the last rank stops one row earlier.

**Result.** At the end rank 0 gathers all strips (`comm.gather`) and saves the grid. With `--time-only` the gather and save are skipped. Timing uses `MPI.Wtime()` between two barriers and reports the maximum over ranks.

**Run command**
```bash
mpirun --hostfile hostfile -n 8 python3 src/distributed/heat_mpi.py --n 1024 --steps 500
```

### 6.3 MPI, naive version (`heat_mpi_naive.py`)
Same program, but each rank calls `Send` and then `Recv`. It is kept on purpose to reproduce a classic halo-exchange deadlock (section 10). Do not use it for measurements.

### 6.4 Ray (`heat_ray.py`)
**Actors.** `class Strip` (decorated with `@ray.remote`) owns one strip: its rows plus two halo rows. Methods:
- `first_row()` and `last_row()` return the strip's boundary rows;
- `step(top_halo, bottom_halo)` stores the neighbours' rows and applies one update;
- `block()` returns the strip's real rows.

**Driver loop (every step).**
1. Ask all actors for their first and last rows (the results are `ObjectRef`s, references to data in Ray's object store).
2. Call `step` on every actor, giving it the neighbours' rows as `ObjectRef`s (`None` at the edges).
3. Wait for all actors with **one** `ray.get` — this acts as the barrier.

At the end the driver collects all `block()`s and stacks them (`np.vstack`).

**Important:** Ray is started with `ray.init(...)` inside one container (`node0`). It is a **single local Ray instance**, not a Ray cluster over the four nodes.

**Run command**
```bash
python3 src/distributed/heat_ray.py --n 1024 --steps 500 --workers 8
```

### 6.5 MPI compared with Ray

| | MPI | Ray |
|---|---|---|
| Who coordinates | Nobody; ranks talk to their neighbours directly | A central driver, every step |
| Communication | Explicit `Sendrecv` messages | `ObjectRef`s moved by Ray |
| Writing the code | Harder: you manage messages and avoid deadlock | Easier: Ray handles scheduling |
| Overhead per step | Low | Higher (scheduling, serialization, driver round trip) |
| Measured speed here | Faster | 1.09x to 1.68x slower |
| When a worker dies | The whole job is killed | A Python exception is raised (`ActorDiedError`) |

## 7. The cluster
- **Four containers** `node0`…`node3` built from the same `Dockerfile` on the network `clusternet`. Each has an SSH server, Open MPI, Python, NumPy, mpi4py and Ray.
- The repository root is **mounted at `/home/student/work`** in every container, so `mpirun` and Ray find the same files on all nodes.
- `node0` is the head node. It starts first (health check on SSH); the other nodes wait for it. Port 2222 of the host maps to SSH on `node0`.
- `hostfile` lists each node with `slots=2`, so `-n 8` fills all eight slots. `mpirun` starts the other ranks over SSH.
- Run commands with `docker exec -u student -w /home/student/work node0 <command>`.

> **Honest note:** these are four containers on **one laptop**. They share the same CPU and memory. This is a real multi-node *layout*, but not four separate machines.

## 8. Correctness testing
**Method.** Run the serial version and the distributed version with the same `n` and `steps`, then compare the saved grids cell by cell:

```
max |serial - distributed|   must be <= 1e-12  ->  PASS
```

| Test | Command | Compares |
|---|---|---|
| `tests/test_correctness.py [n]` | `python3 tests/test_correctness.py 1024` | `results/serial_<n>.npy` and `results/dist_<n>.npy` |
| `tests/test_ray.py [n]` | `python3 tests/test_ray.py 1024` | serial and `results/ray_<n>.npy` |

**Results.** MPI on 8 ranks and Ray with 1, 4 and 8 workers (n = 256 and n = 1024): `max |serial − distributed| = 0.000e+00`, `PASS`.

**Why the difference is exactly zero.** Both versions perform the same operations in the same order on the same old values; distribution only changes which process computes a given cell.

**Gotcha.** The tests need both result files for the same `n`. Without an argument they assume `n = 256`; if `results/serial_256.npy` does not exist the test prints `SKIP` and compares nothing. Pass the `n` you ran.

## 9. Benchmarks and results

### 9.1 Method
- Problem: n = 1024, 500 steps, alpha = 0.2.
- Machine: Hassan's laptop, WSL2, `nproc` = 16, 3.6 GiB RAM visible to WSL.
- Cluster: 4 containers, 2 slots each, Open MPI 4.1.4.
- 3 runs per worker count; the **median** is used. Raw numbers: `benchmarks/results.csv` (MPI) and `benchmarks/ray_results.csv` (Ray).
- MPI timing script: `benchmarks/run_benchmarks.sh` (inside `node0`). Table and chart: `python3 benchmarks/make_speedup.py` (host, needs matplotlib) → `docs/speedup.png`.

### 9.2 MPI results

| workers | median time (s) | speedup | efficiency | min / max (s) |
|---|---|---|---|---|
| 1 | 6.422 | 1.00x | 100% | 6.01 / 6.50 |
| 2 | 6.146 | 1.04x | 52% | 4.85 / 6.92 |
| 4 | 4.014 | 1.60x | 40% | 3.77 / 4.60 |
| 6 | 3.561 | 1.80x | 30% | 3.34 / 3.65 |
| 8 | 4.135 | 1.55x | 19% | 3.25 / 4.69 |

*Speedup = time with 1 worker ÷ time with p workers. Efficiency = speedup ÷ p.*

Observations: the best point is 6 workers (1.80x); 8 workers is slower. With only 3 runs the small differences are not reliable (for example, 2 workers ranged from 4.85 s to 6.92 s).

### 9.3 MPI versus Ray (median of 3 runs, seconds)

| workers | MPI | Ray | Ray / MPI |
|---|---|---|---|
| 1 | 6.422 | 8.027 | 1.25x slower |
| 2 | 6.146 | 6.712 | 1.09x slower |
| 4 | 4.014 | 5.788 | 1.44x slower |
| 8 | 4.135 | 6.945 | 1.68x slower |

Ray with 6 workers was not measured. Likely reasons for Ray's gap (not measured separately): every step goes through the driver, and each remote call has scheduling and serialization overhead.

### 9.4 Control experiment: why is the speedup so low?
Eight serial runs (n = 1024, 500 steps) started at the same time each took about 58.5–59.6 s. One serial run alone took 8.584 s. Each run became about **6.9x slower**, so the total throughput grew only about **1.16x**.
This means the machine gives almost no real parallel capacity to the containers, even though `nproc` reports 16. The likely cause is shared resources under WSL2 (not measured in detail). It explains why even a perfect program could not reach a high speedup here.

### 9.5 Other data points
- Live runs (for example from the web console) vary from run to run: the same serial job took 8.584 s once and about 12 s another time. Only the tables above are the official numbers.
- `benchmarks/results_4096.csv` holds older 4096 x 4096 timings from an earlier setup; it is not used in the analysis above.
- A first attempt to benchmark inside a VirtualBox VM hung at 6 and 8 workers; those numbers are not used (`docs/scaling_analysis.md`).

## 10. Failure analysis: the Send/Recv deadlock
Full write-up: `docs/FAILURE_LOG.md`; evidence: `docs/evidence_failure.txt`, `docs/failure_run_n1024.log`.

- **Symptom.** `heat_mpi_naive.py --n 1024` hangs forever, with no error message, while `--n 256` finishes.
- **Cause.** Every rank calls `Send` first and `Recv` second. A row at n = 1024 is 8192 bytes, above the 4096-byte eager limit of the shared-memory transport, so `Send` waits for a matching `Recv`. All ranks wait in `Send`, so nobody receives: a deadlock. At n = 256 a row is 2048 bytes, the message is buffered and `Send` returns immediately.
- **Checks done.** All containers were healthy; all processes were alive and busy-waiting; raising the eager limit made n = 1024 finish, confirming the cause.
- **Fix.** Use `comm.Sendrecv`, which does the send and the receive in one call. Raising the eager limit is *not* a fix: a larger grid would hang again.
- **Context.** Observed on an earlier 6-rank setup. The naive program was written on purpose to reproduce a known pitfall. The 4096-byte value is the limit of this transport, not a general MPI rule.
- **Demo.** The web console has a *Deadlock demo* button (stops after a 20 s timeout).

## 11. Fault test: killing one worker
Details: `docs/FAULT_TEST.md`; raw output: `docs/fault_test_output.txt`; script: `benchmarks/fault_test.sh`.

**What it does.** For each system it starts a long run (n = 1024, 3000 steps, 8 workers), waits 10 s, then kills one worker with `kill -9` and records what happens.

```bash
bash benchmarks/fault_test.sh 2>&1 | tee docs/fault_test_output.txt
```

**What happened (one run per system).**

| | Ray | MPI |
|---|---|---|
| Killed | one actor process | rank 2 on node1 |
| Message | `ray.exceptions.ActorDiedError: The actor died unexpectedly before finishing this task` | `mpirun noticed that process rank 2 ... exited on signal 9 (Killed)` |
| Exit code | 1 | 137 (= 128 + 9) |
| Result file | not written | not written |

**Meaning.** Neither program recovers, because we implemented no recovery. Ray reports a Python exception that a program could catch; MPI aborts every rank at once. We did *not* test whether Ray can recover: that would need actor restarts and checkpoints, since the dead actor's strip is lost.
**Limits.** One run each, one kill point, one machine, a process kill (not a node or network failure), and Ray ran inside a single container.

## 12. Web console
A small local web page that runs the project's commands on the cluster and shows the output live.

```bash
docker compose up -d --build        # from the repo root
python3 webui/console.py            # then open http://localhost:8080
```
The port can be changed with the `PORT` environment variable (`PORT=8000 python3 webui/console.py`). The code default is 8080.

**Panels**
1. *Cluster*: Status, Check MPI (hostname per rank), Start, Stop.
2. *Options*: number of nodes (1–4), MPI processes (up to 2 per node), grid size n, time steps, Ray workers.
3. *Run*: Serial, MPI, Ray, MPI + check, Ray + check, Full demo, Quick scaling.
4. *Evidence*: Deadlock demo, Same code n = 256, Benchmark results, Kill a Ray worker, Kill an MPI rank.

**Automatic comparison.** After Serial, MPI and Ray runs with the same grid and steps, the page compares them (time, speedup versus serial, MPI versus Ray, which is fastest).

**Design and safety**
- Python standard library only; it runs on the host and calls `docker` / `docker compose`.
- Binds to `127.0.0.1` only; POST requests need a random per-session token; the `Host` header is checked.
- Only a fixed list of actions can run, and every option comes from a fixed list or range. Nothing typed by the user reaches a shell.
- One job at a time; *Stop* kills the running job and cleans leftover processes on all nodes.

**Notes.** Numbers shown by the console are live runs and vary; they are not the official benchmark. *Quick scaling* does one run per point and is for display only. The Kill buttons use the same method as `fault_test.sh`.

## 13. Limitations
- The four nodes are containers on one laptop and share CPU and memory. Results do not predict a real multi-machine cluster.
- Only 3 runs per measurement; small differences are not reliable.
- Ray runs as one local instance in `node0`, not across the nodes; Ray with 6 workers was not measured.
- The reasons given for Ray's slowness and for the low speedup are plausible explanations, not separately measured.
- The fault test is one run per system and a process kill only. No recovery was implemented or tested.
- Decomposition is 1D (row strips). A 2D decomposition was not implemented.

## 14. Troubleshooting
| Problem | What to do |
|---|---|
| Containers do not start / names already used | Stop the course cluster first (same container names), then `docker compose up -d --build`. |
| `docker compose` not found | Use `docker-compose` (with a dash), or install Docker Compose. |
| One node fails to start (for example a timeout from the container runtime) | Start it again: `docker compose up -d node3`. |
| `mpirun` hangs | Check `docker compose ps` (all four Up), then test `mpirun ... hostname`. With the naive program a hang at n = 1024 is expected (section 10). |
| `SKIP: results/serial_256.npy not found` | Pass the `n` you ran: `python3 tests/test_correctness.py 1024`, after running serial and MPI with that `n`. |
| Leftover processes after a stopped run | The console's *Stop* cleans them; otherwise run `pkill -f "heat_(serial|mpi|ray)|ray::|raylet|gcs_server"` inside the node. |
| Web console does not open | Check the port in the command output (8080 by default) and that you start it from the repo root. |
| Git push rejected (fetch first) | Run `git pull --no-rebase`, then push again. |

## 15. Team, process and AI disclosure
| Member | Part |
|---|---|
| Hassan Ali (`hasan1777`) | Cluster (Docker), serial and MPI code, deadlock demo, official benchmarks, fault test, integration |
| Malak Emad Hassan (`malak775-0`) | Ray version and its test |
| Nedaa Nader Abdullah (`nedaanaderv`) | Speedup chart and scaling analysis |
| Mustafa Sameh Salem (`mustafasaaam`) | Architecture diagram and README text |
| Mostafa Adel Abdelfattah (`mostafaadelabdulfattah-max`) | Web console |
| Mahmoud Radi El-Gamal (`MahmoudElgamal77`) | Clone test and demo video (see `CONTRIBUTIONS.md` and `docs/members/`) |

- **Workflow.** Each member works on a branch and commits from their own GitHub account; the history matches `CONTRIBUTIONS.md`. The official measurements were taken on one machine (Hassan's) and analysed by Nedaa.
- **AI use.** We used an AI assistant (Claude). It is disclosed in commit messages (`AI assistance: Claude`) and in `docs/members/`. Every member is expected to understand and be able to explain their own part.
- **Secrets.** No tokens, passwords or `.env` files are committed (`.env` is in `.gitignore`).
- **Release.** Tag `v1.0` marks the delivered version.

## 16. Glossary
- **Rank:** the number of an MPI process (0 to 7 here).
- **Slot:** one place for an MPI process on a node (`slots=2` in the hostfile).
- **Halo rows:** extra copies of a neighbour's boundary rows, kept so a strip can update its own edge rows.
- **Sendrecv:** an MPI call that sends and receives at the same time.
- **Deadlock:** processes waiting for each other forever.
- **Eager limit:** the message size up to which a send returns immediately by buffering the message.
- **Actor (Ray):** a Python object living in its own process that keeps state between calls.
- **ObjectRef:** a reference to data in Ray's object store.
- **Driver:** the main Ray script that creates actors and coordinates the steps.
- **Speedup / efficiency:** time with 1 worker ÷ time with p workers; speedup ÷ p.
- **Median:** the middle value of the three runs.
