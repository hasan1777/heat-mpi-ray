# up / run / test / bench / down   (run from the repo root on the host)
EXEC=docker exec -u student -w /home/student/work node0

up:
	docker compose up -d --build
	$(EXEC) bash -lc 'python3 -c "import ray, numpy, mpi4py; print(\"ray\", ray.__version__)"'

run:
	$(EXEC) python3 src/serial/heat_serial.py --n 1024 --steps 500

test:
	$(EXEC) python3 tests/test_correctness.py

bench:
	$(EXEC) bash benchmarks/run_benchmarks.sh

down:
	docker compose down
