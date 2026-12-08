# Heat diffusion on a 3-node cluster: MPI vs Ray  <!-- 1. title + one-line pitch with a measured number (fill at the end) -->

## 2. Team
SCx61 Distributed Computing, BFCAI Benha University, Fall 2026. Supervisor: Eng. Nourhan Sabir.
| Name | GitHub |
|---|---|
|  |  |

## 3. Demo
<!-- video link + one GIF/screenshot -->

## 4. The problem
Simulating how heat spreads over a plate needs millions of cell updates per step. One process is too slow for large grids. Splitting the grid forces neighbours to exchange boundary rows every step, so communication becomes the limit.

## 5. Architecture
<!-- docs/architecture.png + 5 lines: nodes, what each does, what moves between them -->

## 6. Quick start
```bash
git clone https://github.com/<you>/<repo>.git && cd <repo>
docker compose up -d --build
make run        # serial baseline
make test       # serial == distributed (PASS/FAIL)
make bench
docker compose down
```

## 7. Results
<!-- benchmark table + docs/speedup.png -->

## 8. Correctness
<!-- how we proved distributed == serial (tests/test_correctness.py, tolerance) -->

## 9. What broke and how we fixed it
<!-- 3 lines + link to docs/FAILURE_LOG.md -->

## 10. Limitations and next steps
<!-- honest: where distribution did NOT help -->

## 11. Tech stack
Python 3, Docker Compose, Open MPI 4.1.4, mpi4py, Ray 2.60.0, NumPy (fill exact versions).

## 12. Acknowledgements
SCx61 Distributed Computing, Faculty of Computers and AI, Benha University; instructor and TA Eng. Nourhan Sabir.

## Our extension
MPI vs Ray on the same simulation (time per step), plus a fault test: stop one worker mid-run and record what each system does.
