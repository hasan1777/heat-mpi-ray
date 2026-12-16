#!/usr/bin/env python3
"""Local web console for the SCx61 heat-diffusion project (MPI vs Ray).

    python3 webui/console.py          then open  http://localhost:8080

Every button runs a FIXED command (from a whitelist) with a few validated numbers
(nodes, ranks, grid size, steps, Ray workers). Nothing typed on the page is ever
passed to a shell. The page only listens on 127.0.0.1, and every POST needs a random
token that the server puts into the page when it starts. Python standard library only.
"""
import hmac
import http.server
import json
import os
import re
import secrets
import shlex
import shutil
import signal
import subprocess
import sys
import threading
import time
from urllib.parse import parse_qs, urlparse

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
BIND = "127.0.0.1"
PORT = int(os.environ.get("PORT", "8080"))
TOKEN = secrets.token_urlsafe(24)
WORKDIR = "/home/student/work"
ALL_NODES = ["node0", "node1", "node2", "node3"]
SLOTS = 2                      # MPI slots per node (same as hostfile)
SIZES = [128, 256, 512, 1024, 2048]
STEPS = [50, 100, 200, 500, 1000]
CLEAN_RE = r"heat_(serial|mpi|ray)|ray::|raylet|gcs_server"
# Ray prints these harmless warnings on every start; we hide only these exact lines.
NOISE = ("authentication_token_setup", "services.py", "worker.py", "/dev/shm")

# --------------------------------------------------------------------------- commands
_compose = None


def compose():
    """docker compose (v2 plugin) or docker-compose (v1), whichever exists."""
    global _compose
    if _compose is None:
        try:
            r = subprocess.run(["docker", "compose", "version"], capture_output=True, timeout=20)
            ok = r.returncode == 0
        except Exception:
            ok = False
        if ok:
            _compose = ["docker", "compose"]
        elif shutil.which("docker-compose"):
            _compose = ["docker-compose"]
        else:
            _compose = ["docker", "compose"]
    return list(_compose)


def inside(node, *args):
    return ["docker", "exec", "-u", "student", "-w", WORKDIR, node, *args]


def step(cmd, show=None, timeout=900, ok=(0,), noise=False, collect=None):
    return {"cmd": cmd, "show": show or shlex.join(cmd), "timeout": timeout,
            "ok": ok, "noise": noise, "collect": collect}


def x(node, *args, **kw):
    """A step that runs `args` inside container `node`."""
    return step(inside(node, *args), show=f"[{node}] " + shlex.join(args), **kw)


def hosts(nodes):
    return ",".join(f"{n}:{SLOTS}" for n in ALL_NODES[:nodes])


def mpirun(p, script, *extra):
    return ["mpirun", "--host", hosts(p["nodes"]), "-n", str(p["ranks"]),
            "python3", script, "--n", str(p["n"]), "--steps", str(p["steps"]), *extra]


def s_serial(p):
    return x("node0", "python3", "src/serial/heat_serial.py", "--n", str(p["n"]), "--steps", str(p["steps"]))


def s_mpi(p, *extra, **kw):
    return x("node0", *mpirun(p, "src/distributed/heat_mpi.py", *extra), **kw)


def s_ray(p):
    return x("node0", "python3", "src/distributed/heat_ray.py", "--n", str(p["n"]),
             "--steps", str(p["steps"]), "--workers", str(p["workers"]), noise=True)


def s_test_mpi(p):
    return x("node0", "python3", "tests/test_correctness.py", str(p["n"]))


def s_test_ray(p):
    return x("node0", "python3", "tests/test_ray.py", str(p["n"]))


def pkill_naive(p):
    return [step(inside(n, "pkill", "-f", "heat_mpi_naive"), show=f"[{n}] pkill -f heat_mpi_naive",
                 timeout=20, ok=(0, 1)) for n in ALL_NODES[:p["nodes"]]]


def fault_plan(action):
    """Kill ONE worker in the middle of a run (same method as benchmarks/fault_test.sh)."""
    clean = [step(inside(n, "pkill", "-f", CLEAN_RE), show=f"[{n}] clean leftovers", timeout=20, ok=(0, 1))
             for n in ALL_NODES]
    wait = ("for i in $(seq 1 60); do grep -q 'EXIT CODE' {log} && break; sleep 2; done; tail -n 10 {log}")
    if action == "fault_ray":
        launch = ("rm -f /tmp/f_ray.log; (python3 src/distributed/heat_ray.py --n 1024 --steps 3000 --workers 8 "
                  "> /tmp/f_ray.log 2>&1; echo \"EXIT CODE: $?\" >> /tmp/f_ray.log)")
        kill = ('pgrep -af "ray::[S]trip" | head -3; echo "actors alive: $(pgrep -f "ray::[S]trip" | wc -l)"; '
                'V=$(pgrep -f "ray::[S]trip" | head -1); echo "killing pid $V"; kill -9 $V')
        node, title, log = "node0", "Fault test: kill one Ray actor (n=1024, 3000 steps, 8 workers)", "/tmp/f_ray.log"
    else:
        launch = ("rm -f /tmp/f_mpi.log; (mpirun --host %s -n 8 python3 src/distributed/heat_mpi.py "
                  "--n 1024 --steps 3000 > /tmp/f_mpi.log 2>&1; echo \"EXIT CODE: $?\" >> /tmp/f_mpi.log)"
                  % hosts(4))
        kill = 'V=$(pgrep -f "[h]eat_mpi.py" | head -1); echo "killing rank pid $V on node1"; kill -9 $V'
        node, title, log = "node1", "Fault test: kill one MPI rank (n=1024, 3000 steps, 8 ranks)", "/tmp/f_mpi.log"
    return title, clean + [
        step(["docker", "exec", "-d", "-u", "student", "-w", WORKDIR, "node0", "bash", "-c", launch],
             show="[node0] start the run in the background", timeout=30),
        step(["sleep", "10"], show="wait 10 s, then kill one worker", timeout=20),
        x(node, "bash", "-c", kill, timeout=30),
        x("node0", "bash", "-c", wait.format(log=log), timeout=150)] + clean


def plan(action, p):
    """Return (title, [steps]) for an action, or None when unknown."""
    if action == "status":
        return "Cluster status", [step(compose() + ["ps"], timeout=60)]
    if action == "up":
        return "Start cluster (4 containers)", [step(compose() + ["up", "-d"], timeout=600),
                                                 step(compose() + ["ps"], timeout=60)]
    if action == "down":
        return "Stop cluster", [step(compose() + ["down"], timeout=300)]
    if action == "mpi_check":
        q = dict(p, ranks=p["nodes"] * SLOTS)
        return f"MPI check: {q['ranks']} ranks on {p['nodes']} node(s)", [
            x("node0", "mpirun", "--host", hosts(p["nodes"]), "-n", str(q["ranks"]), "hostname", timeout=120)]
    if action == "serial":
        return "Serial run", [s_serial(p)]
    if action == "mpi":
        return f"MPI run ({p['ranks']} ranks, {p['nodes']} node(s))", [s_mpi(p)]
    if action == "ray":
        return f"Ray run ({p['workers']} workers)", [s_ray(p)]
    if action == "verify_mpi":
        return "MPI + correctness check", [s_serial(p), s_mpi(p), s_test_mpi(p)]
    if action == "verify_ray":
        return "Ray + correctness check", [s_serial(p), s_ray(p), s_test_ray(p)]
    if action == "demo":
        return "Full demo (serial, MPI, Ray, both checks)", [
            s_serial(p), s_mpi(p), s_test_mpi(p), s_ray(p), s_test_ray(p)]
    if action == "scaling":
        counts = [r for r in (1, 2, 4, 8) if r <= p["nodes"] * SLOTS]
        st = [s_mpi(dict(p, ranks=r), "--time-only", collect=r) for r in counts]
        return "Quick scaling (one run per point, NOT the official benchmark)", st
    if action == "deadlock":
        r = max(p["ranks"], 2)
        return "Deadlock demo (Send-before-Recv, n=1024)", [
            x("node0", "timeout", "20", "mpirun", "--tag-output", "--host", hosts(p["nodes"]), "-n", str(r),
              "python3", "src/distributed/heat_mpi_naive.py", "--n", "1024", "--steps", "5",
              timeout=60, ok=(0, 124)),
            *pkill_naive(p)]
    if action == "naive256":
        r = max(p["ranks"], 2)
        return "Same naive code with a small grid (n=256) works", [
            x("node0", "timeout", "40", "mpirun", "--tag-output", "--host", hosts(p["nodes"]), "-n", str(r),
              "python3", "src/distributed/heat_mpi_naive.py", "--n", "256", "--steps", "5", timeout=90)]
    if action in ("fault_ray", "fault_mpi"):
        return fault_plan(action)
    if action == "results":
        return "Benchmark results (measured earlier)", [
            x("node0", "cat", "benchmarks/results.csv", timeout=30),
            x("node0", "cat", "benchmarks/ray_results.csv", timeout=30)]
    return None


# --------------------------------------------------------------------------- validation
def parse_params(d):
    def i(name, lo=None, hi=None, allowed=None):
        v = d.get(name)
        if isinstance(v, bool) or not isinstance(v, int):
            if isinstance(v, str) and re.fullmatch(r"\d{1,5}", v):
                v = int(v)
            else:
                raise ValueError(f"{name} must be a whole number")
        if allowed is not None and v not in allowed:
            raise ValueError(f"{name} must be one of {allowed}")
        if lo is not None and not (lo <= v <= hi):
            raise ValueError(f"{name} must be between {lo} and {hi}")
        return v
    p = {"nodes": i("nodes", 1, 4), "n": i("n", allowed=SIZES), "steps": i("steps", allowed=STEPS),
         "workers": i("workers", 1, 8)}
    p["ranks"] = i("ranks", 1, p["nodes"] * SLOTS)
    if p["n"] < p["ranks"] * 4:
        raise ValueError("grid size is too small for that many ranks")
    return p


# --------------------------------------------------------------------------- job runner
class Runner:
    def __init__(self):
        self.lock = threading.Lock()
        self.lines, self.running, self.label = [], False, ""
        self.result, self.t0, self.t1 = None, 0.0, 0.0
        self.proc, self.stop_flag, self.job_id = None, False, 0

    def add(self, text):
        with self.lock:
            self.lines.append(text)

    def start(self, title, steps):
        with self.lock:
            if self.running:
                return False
            self.lines, self.running, self.label = [], True, title
            self.result, self.t0, self.t1, self.stop_flag = None, time.time(), 0.0, False
            self.job_id += 1
        threading.Thread(target=self._run, args=(self.job_id, title, steps), daemon=True).start()
        return True

    def _kill(self, proc):
        try:
            os.killpg(proc.pid, signal.SIGTERM)
            time.sleep(1.0)
            if proc.poll() is None:
                os.killpg(proc.pid, signal.SIGKILL)
        except (ProcessLookupError, PermissionError):
            pass

    def _run(self, jid, title, steps):
        ok, collected = True, {}
        self.add(f"=== {title} ===")
        for k, st in enumerate(steps, 1):
            if self.stop_flag:
                ok = False
                break
            self.add(f"$ {st['show']}")
            t_step, hidden, times = time.time(), 0, []
            try:
                proc = subprocess.Popen(st["cmd"], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                        errors="replace", bufsize=1, cwd=ROOT, start_new_session=True)
            except FileNotFoundError:
                self.add("ERROR: 'docker' was not found. Is Docker installed and running?")
                ok = False
                break
            self.proc = proc
            timed_out = {"v": False}

            def watchdog(pr=proc, t=st["timeout"]):
                timed_out["v"] = True
                self._kill(pr)
            timer = threading.Timer(st["timeout"], watchdog)
            timer.start()
            for line in proc.stdout:
                line = line.rstrip("\n")
                if st["noise"] and any(w in line for w in NOISE):
                    hidden += 1
                    continue
                m = re.search(r"time=([0-9.]+)", line)
                if m:
                    times.append(float(m.group(1)))
                self.add(line)
            rc = proc.wait()
            timer.cancel()
            self.proc = None
            if hidden:
                self.add(f"({hidden} harmless Ray warning lines hidden)")
            if st["collect"] is not None and times:
                collected[st["collect"]] = times[-1]
            if self.stop_flag:
                ok = False
                break
            if timed_out["v"]:
                self.add(f"[step {k}: TIMEOUT after {st['timeout']} s - FAILED]")
                ok = False
                break
            if rc in st["ok"]:
                if rc == 124:
                    self.add("[timeout reached: the program hung (expected for this demo)]")
                else:
                    self.add(f"[step {k}/{len(steps)} done in {time.time() - t_step:.1f} s]")
            else:
                self.add(f"[step {k}: exit code {rc} - FAILED]")
                ok = False
                break
        if collected and ok:
            base = collected[min(collected)]
            self.add("")
            self.add("ranks | time (s) | speedup vs first row")
            for r in sorted(collected):
                self.add(f"{r:>5} | {collected[r]:>8.3f} | {base / collected[r]:.2f}x")
            self.add("(single run per point - use benchmarks/run_benchmarks.sh for official numbers)")
        if self.stop_flag:
            self._cleanup()
            self.add("[stopped by user]")
        with self.lock:
            self.running, self.t1 = False, time.time()
            self.result = {"ok": bool(ok and not self.stop_flag), "stopped": self.stop_flag}

    def _cleanup(self):
        for n in ALL_NODES:
            try:
                subprocess.run(inside(n, "pkill", "-f", CLEAN_RE), capture_output=True, timeout=15)
            except Exception:
                pass

    def stop(self):
        with self.lock:
            if not self.running:
                return False
            self.stop_flag = True
            proc = self.proc
        if proc is not None:
            self._kill(proc)
        return True

    def snapshot(self, since):
        with self.lock:
            end = self.t1 if (not self.running and self.t1) else time.time()
            return {"running": self.running, "label": self.label, "lines": self.lines[since:],
                    "next": len(self.lines), "result": self.result,
                    "elapsed": round(end - self.t0, 1) if self.t0 else 0, "job": self.job_id}


RUN = Runner()

# --------------------------------------------------------------------------- web page
STATIC = os.path.join(os.path.dirname(os.path.abspath(__file__)), "static")
FILES = {"/": ("index.html", "text/html"), "/style.css": ("style.css", "text/css"),
         "/app.js": ("app.js", "application/javascript")}
# --------------------------------------------------------------------------- http server
ALLOWED_HOSTS = {f"127.0.0.1:{PORT}", f"localhost:{PORT}"}


class Handler(http.server.BaseHTTPRequestHandler):
    server_version = "heat-console"

    def log_message(self, *a):
        pass

    def _send(self, code, body, ctype="application/json"):
        data = body if isinstance(body, bytes) else body.encode()
        self.send_response(code)
        self.send_header("Content-Type", ctype + "; charset=utf-8")
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("X-Frame-Options", "DENY")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Content-Security-Policy",
                         "default-src 'none'; style-src 'self'; script-src 'self'; connect-src 'self'")
        self.end_headers()
        self.wfile.write(data)

    def _json(self, code, obj):
        self._send(code, json.dumps(obj))

    def _host_ok(self):
        if self.headers.get("Host", "") not in ALLOWED_HOSTS:
            self._json(403, {"error": "bad host"})
            return False
        return True

    def do_GET(self):
        if not self._host_ok():
            return
        u = urlparse(self.path)
        if u.path in FILES:
            name, ctype = FILES[u.path]
            with open(os.path.join(STATIC, name), "rb") as f:
                data = f.read()
            if name == "index.html":
                data = data.replace(b"__TOKEN__", TOKEN.encode())
            self._send(200, data, ctype)
        elif u.path == "/api/config":
            self._json(200, {"sizes": SIZES, "steps": STEPS, "slots": SLOTS, "nodes": len(ALL_NODES)})
        elif u.path == "/api/state":
            q = parse_qs(u.query)
            try:
                since = max(0, int(q.get("since", ["0"])[0]))
            except ValueError:
                since = 0
            self._json(200, RUN.snapshot(since))
        else:
            self._json(404, {"error": "not found"})

    def do_POST(self):
        if not self._host_ok():
            return
        if not hmac.compare_digest(self.headers.get("X-Token", ""), TOKEN):
            self._json(403, {"error": "bad token"})
            return
        try:
            ln = int(self.headers.get("Content-Length", "0"))
            if ln > 4096:
                raise ValueError("body too large")
            data = json.loads(self.rfile.read(ln) or b"{}")
            if not isinstance(data, dict):
                raise ValueError("bad body")
        except Exception:
            self._json(400, {"error": "bad request"})
            return
        if self.path == "/api/stop":
            self._json(200, {"stopped": RUN.stop()})
            return
        if self.path != "/api/run":
            self._json(404, {"error": "not found"})
            return
        action = data.get("action")
        if not isinstance(action, str):
            self._json(400, {"error": "bad action"})
            return
        try:
            p = parse_params(data)
        except ValueError as e:
            self._json(400, {"error": str(e)})
            return
        pl = plan(action, p)
        if pl is None:
            self._json(400, {"error": "unknown action"})
            return
        if not RUN.start(*pl):
            self._json(409, {"error": "a job is already running"})
            return
        self._json(200, {"started": True})


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    srv = Server((BIND, PORT), Handler)
    print(f"Heat console: http://localhost:{PORT}   (Ctrl+C to quit)")
    print(f"Project folder: {ROOT}")
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        print("\nbye")
        RUN.stop()


if __name__ == "__main__":
    sys.exit(main())
