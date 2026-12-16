"use strict";
const TOKEN = document.querySelector('meta[name=token]').content;
const $ = id => document.getElementById(id), log = $("log"), out = $("out");
let SLOTS = 2, since = 0, timer = null, pending = null, RUNS = [];
const range = (a, b) => Array.from({length: b - a + 1}, (_, i) => a + i);
const fill = (sel, vals, def) => sel.innerHTML = vals.map(v => `<option${v == def ? " selected" : ""}>${v}</option>`).join("");
const esc = s => s.replace(/[&<>]/g, c => ({"&": "&amp;", "<": "&lt;", ">": "&gt;"}[c]));
const mmss = s => { s = Math.floor(s || 0); return String(Math.floor(s / 60)).padStart(2, "0") + ":" + String(s % 60).padStart(2, "0"); };
function clamp() {
  const max = +$("nodes").value * SLOTS, cur = Math.min(+$("ranks").value || max, max);
  fill($("ranks"), range(1, max), cur);
  $("slots").textContent = `MPI uses the first ${$("nodes").value} node(s): ${SLOTS} slots each = up to ${max} processes. Ray runs inside node0.`;
}
function cls(l) {
  if (l.startsWith("$ ")) return "c"; if (l.startsWith("===")) return "t";
  if (/\bPASS\b/.test(l)) return "g"; if (/FAIL|ERROR|TIMEOUT/.test(l)) return "r";
  return l.startsWith("[") ? "m" : "";
}
/* ---- automatic comparison: parse "serial|mpi|ray n=.. steps=.. [ranks|workers=..] ... time=.. s" ---- */
const HEAD = /^(serial|mpi|ray) n=(\d+) steps=(\d+)(?: (?:ranks|workers)=(\d+))?/, TIME = /time=([\d.]+) s/;
function scan(lines) {
  let changed = false;
  for (const l of lines) {
    const h = HEAD.exec(l), t = TIME.exec(l);
    if (h) pending = {tool: h[1], n: +h[2], steps: +h[3], par: +h[4] || 1};
    if (t && pending) { RUNS.push({...pending, time: +t[1]}); pending = null; changed = true; }
  }
  if (changed) render();
}
function render() {
  const last = RUNS[RUNS.length - 1], by = {};
  RUNS.filter(r => r.n === last.n && r.steps === last.steps).forEach(r => by[r.tool] = r);
  const keys = ["serial", "mpi", "ray"].filter(k => by[k]), max = Math.max(...keys.map(k => by[k].time));
  const best = keys.reduce((a, k) => by[k].time < by[a].time ? k : a, keys[0]), ser = by.serial;
  const names = {serial: ["Serial", "1 process"], mpi: ["MPI", ""], ray: ["Ray", ""]};
  $("cmp").hidden = false; $("cmpcfg").textContent = `grid ${last.n}×${last.n} · ${last.steps} steps`;
  const rows = $("cmprows"); rows.textContent = "";
  for (const k of keys) {
    const r = by[k], d = document.createElement("div"); d.className = "row" + (k === best && keys.length > 1 ? " win" : "");
    const sub = k === "mpi" ? `${r.par} processes` : k === "ray" ? `${r.par} workers` : names[k][1];
    const sp = ser && k !== "serial" ? ser.time / r.time : null;
    d.innerHTML = `<div class="lbl">${names[k][0]}<small>${sub}</small></div><div class="track"><div class="fill ${k}"></div></div>` +
      `<div class="tm">${r.time.toFixed(2)} s</div><div class="tag${sp ? (sp >= 1 ? " up" : " dn") : ""}">${sp ? sp.toFixed(2) + "×" : "baseline"}</div>`;
    rows.appendChild(d); requestAnimationFrame(() => d.querySelector(".fill").style.width = Math.max(4, r.time / max * 100) + "%");
  }
  const n = [];
  if (keys.length > 1) n.push(`<b>Fastest:</b> ${names[best][0]} (${by[best].time.toFixed(2)} s)`);
  if (ser && by.mpi) n.push(`<b>MPI vs Serial:</b> ${(ser.time / by.mpi.time).toFixed(2)}× speedup, efficiency ${(ser.time / by.mpi.time / by.mpi.par * 100).toFixed(0)}% on ${by.mpi.par} processes`);
  if (ser && by.ray) n.push(`<b>Ray vs Serial:</b> ${(ser.time / by.ray.time).toFixed(2)}× speedup on ${by.ray.par} workers`);
  if (by.mpi && by.ray) { const f = by.mpi.time <= by.ray.time ? ["MPI", "Ray", by.ray.time / by.mpi.time] : ["Ray", "MPI", by.mpi.time / by.ray.time];
    n.push(`<b>MPI vs Ray:</b> ${f[0]} is ${f[2].toFixed(2)}× faster than ${f[1]}`); }
  if (keys.some(k => k !== "serial" && ser && by[k].time > ser.time)) n.push("A slower-than-serial result is normal on small grids: communication overhead beats the work. Try a bigger n.");
  if (keys.length < 3) n.push("Run Serial, MPI and Ray with the same n and steps (or press Full demo) to compare all three.");
  $("cmpnote").innerHTML = n.map(x => `<div>${x}</div>`).join("");
}
function add(lines) {
  if (!lines.length) return;
  scan(lines);
  const stick = out.scrollTop + out.clientHeight >= out.scrollHeight - 30;
  log.insertAdjacentHTML("beforeend", lines.map(l => { const c = cls(l);
    return (c ? `<span class="${c}">` : "") + esc(l) + (c ? "</span>" : ""); }).join("\n") + "\n");
  if (stick) out.scrollTop = out.scrollHeight;
}
function setBusy(b) { document.querySelectorAll("button[data-a]").forEach(x => x.disabled = b); $("stop").disabled = !b; }
function pill(text, c) {
  $("state").textContent = text; $("state").className = "pill " + (c || "");
  $("bstate").className = "bst " + (c || ""); $("bstate").lastChild.textContent = text === "idle" ? "Ready" : text[0].toUpperCase() + text.slice(1);
  $("prog").className = "prog " + (c === "run" ? "run" : c === "ok" ? "ok" : c === "bad" ? "bad" : "");
}
async function post(path, body) {
  const r = await fetch(path, {method: "POST", headers: {"Content-Type": "application/json", "X-Token": TOKEN}, body: JSON.stringify(body || {})});
  return [r.status, await r.json().catch(() => ({}))];
}
async function poll() {
  try {
    const s = await (await fetch(`/api/state?since=${since}`)).json();
    add(s.lines); since = s.next; $("what").textContent = s.label ? "· " + s.label : ""; $("clock").textContent = mmss(s.elapsed);
    if (s.running) { pill("running", "run"); setBusy(true); timer = setTimeout(poll, 500); return; }
    setBusy(false);
    if (s.result) s.result.stopped ? pill("stopped", "off") : s.result.ok ? pill("finished OK", "ok") : pill("failed", "bad");
    else pill("idle");
  } catch (e) { add(["[lost connection to the console]"]); setBusy(false); pill("failed", "bad"); }
}
async function init() {
  const c = await (await fetch("/api/config")).json(); SLOTS = c.slots;
  fill($("nodes"), range(1, c.nodes), c.nodes); fill($("n"), c.sizes, 1024); fill($("steps"), c.steps, 500);
  fill($("workers"), range(1, 8), 4); $("nodes").onchange = clamp; clamp(); poll();
}
document.querySelectorAll("button[data-a]").forEach(b => b.onclick = async () => {
  const body = {action: b.dataset.a, nodes: +$("nodes").value, ranks: +$("ranks").value, n: +$("n").value, steps: +$("steps").value, workers: +$("workers").value};
  log.textContent = ""; since = 0; pending = null; pill("starting", "run"); setBusy(true);
  const [code, j] = await post("/api/run", body);
  if (code !== 200) { add(["ERROR: " + (j.error || code)]); setBusy(false); pill("idle"); return; }
  poll();
});
$("stop").onclick = async () => { $("stop").disabled = true; await post("/api/stop"); clearTimeout(timer); poll(); };
$("clear").onclick = () => { log.textContent = ""; RUNS = []; pending = null; $("cmp").hidden = true; };
$("copy").onclick = () => navigator.clipboard.writeText(log.textContent);
init();
