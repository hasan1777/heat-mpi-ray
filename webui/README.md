# Web console (webui/)

A small browser UI that runs the project's commands on the Docker cluster and shows the output live.
Runs on the **host** (not inside a container). Needs Python 3 and Docker.

```
docker compose up -d --build      # from the repo root
python3 webui/console.py          # then open http://localhost:8000
```

- `console.py`: tiny server (standard library only). Only a fixed list of actions can run; values come from fixed lists, nothing typed reaches a shell.
- `static/index.html`, `style.css`, `app.js`: the page.
- After Serial, MPI and Ray runs with the same grid and steps, the page compares them automatically (time, speedup, MPI vs Ray).
- The quick scaling button is not the official benchmark; official numbers are in `benchmarks/`.
