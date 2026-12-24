#!/usr/bin/env python3
"""Hydra vs any hh checkout.  run_bench.py --hh PATH [--reflex NAME|all] [--seeds ...] [--organs ...] --out FILE.json

Default path: IN-PROCESS. The harness's own hh/embody.py Loop is imported and ticked once per organ per tick; the
reflex is imported in the same interpreter; the Go world is a subprocess spoken to once per tick. No jail, no event log.
--stdio uses the checkout's real run_harness (bwrap world + bwrap reflex + events.jsonl), one line per organ per tick.
No mind in either: wakes are counted, never served."""
import argparse, importlib.util, json, os, subprocess, sys, tempfile, time
from collections import Counter
from pathlib import Path
from statistics import fmean
HERE = Path(__file__).resolve().parent
SERVER = HERE / "bridge/world/hydra-serve"

def load(path, name):
    spec = importlib.util.spec_from_file_location(name, path); m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m); return m

def states(m, prev):
    """One JSON-able state per organ, field for field what hhserve.go prints in per-organ mode."""
    t, done = m["t"], m["done"]; n = len(prev["mode"]) if prev else len(m["mode"])
    for i in range(n):
        s = {"done": done, "organ": i, "subject": f"o{i}", "t": t}
        if t == 0: s["calib"] = m["calib"][i]
        else:
            s["reward"], s["kept"] = m["reward"][i], m["kept"][i]
            s["last"] = [prev["mode"][i], prev["load"][i], prev["out"][i]]
        if not done:
            s["mode"], s["load"] = m["mode"][i], m["load"][i]
            if "cue" in m: s["cue"] = m["cue"][i]
        yield s

def inproc(hh, reflex, seed, organs, ticks=3200, tier2=False, tweak=None, rtweak=None):
    composite = Path(reflex).stem.startswith("composite")
    embody, body = load(Path(hh) / "hh/embody.py", "embody_uut"), load(reflex, "propose_uut")
    for k, v in (tweak or {}).items(): assert hasattr(embody, k), k; setattr(embody, k, v)
    for k, v in (rtweak or {}).items(): assert hasattr(body, k), k; setattr(body, k, v)
    loop, propose = embody.Loop(), body.propose
    p = subprocess.Popen([str(SERVER), "-batch", f"-organs={organs}", f"-seed={seed}", f"-ticks={ticks}",
                          f"-tier2={str(tier2).lower()}"], stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    prev, wakes, by_t, kept, chosen, spent = None, Counter(), [], 0, Counter(), 0.
    for line in p.stdout:
        m = json.loads(line); out = []; w = 0
        t0 = time.perf_counter()
        for s in ([m] if composite else states(m, prev)):
            step = loop.tick(s, propose); b = step["bet"]
            if composite: out = b["act"] if b else [0.] * organs
            else: out.append(b["act"] if b else 0.)
            if step["wake"]: w += 1; wakes[step["wake"]] += 1
            if step["result"]: kept += step["result"]["kept"]
        spent += time.perf_counter() - t0
        by_t.append(w)
        if m["done"]: summary = m["summary"]; break
        p.stdin.write((json.dumps(out) + "\n").encode()); p.stdin.flush()
        prev = {"mode": m["mode"], "load": m["load"], "out": out}
    p.stdin.close(); p.wait()
    a, b, c = summary["boundaries"]
    return dict(summary, wakes=dict(wakes), kept_rate=kept / (ticks * (1 if composite else organs)), ids=len(loop.score),
                wakes_by_phase=[sum(by_t[1:a+1]), sum(by_t[a+1:b+1]), sum(by_t[b+1:c+1]), sum(by_t[c+1:])],
                ticks_with_a_wake=sum(x > 0 for x in by_t), harness_us_per_tick=spent * 1e6 / ticks,
                harness_us_per_bet=spent * 1e6 / ticks / organs, path="in-process Loop")

def stdio(hh, reflex, seed, organs, ticks, tier2=False, keep=None):
    """The real runner in a child interpreter so any checkout can be used."""
    composite = Path(reflex).stem.startswith("composite")
    d = Path(keep or tempfile.mkdtemp(prefix="hydra-hh-")); (d / "body").mkdir(parents=True, exist_ok=True)
    (d / "body/propose.py").write_bytes(Path(reflex).read_bytes())
    code = f'''
import sys, json, time; sys.path.insert(0, {str(Path(hh).resolve())!r})
from pathlib import Path
from hh.runner import RunConfig, run_harness
from hh.sandbox import bwrap_available
t = time.perf_counter()
s = run_harness(RunConfig(world=Path({str(HERE / "bridge/world/world.py")!r}), mind_cmd=[], run_dir=Path({str(d)!r}), quiet=True,
  world_env=(("HYDRA_ORGANS","{organs}"),("HYDRA_SEED","{seed}"),("HYDRA_TICKS","{ticks}"),("HYDRA_TIER2","{str(tier2).lower()}"),("HYDRA_BATCH","{str(composite).lower()}"))))
print(json.dumps(dict(s, wall=time.perf_counter() - t, bwrap=bwrap_available())))'''
    r = json.loads(subprocess.run([sys.executable, "-c", code], capture_output=True, text=True, check=True).stdout)
    log = d / "state/events.jsonl"; wakes = Counter(); last = None
    with log.open() as fh:
        for line in fh:
            e = json.loads(line)
            if e["name"].startswith("embody."): last = e["payload"]
            if e["name"] == "embody.wake": wakes[e["payload"]["wake"]] += 1
    n = (1 if composite else organs) * (ticks + 1)
    return dict(last["state"]["summary"], wakes=dict(wakes), kept_rate=r["kept"] / (ticks * (1 if composite else organs)), ids=len(r["scores"]),
                wall_s=r["wall"], us_per_observation=r["wall"] * 1e6 / n, ms_per_tick=r["wall"] * 1e3 / ticks,
                log_bytes=log.stat().st_size, log_bytes_per_observation=log.stat().st_size / n, bwrap=r["bwrap"],
                path="run_harness stdio+jsonl", run_dir=str(d), loop_scores=r["scores"] if keep else None)

def main():
    ap = argparse.ArgumentParser(); A = ap.add_argument
    A("--hh", required=True); A("--reflex", default="all"); A("--seeds", type=int, nargs="+", default=[101, 102, 103, 104, 105])
    A("--organs", type=int, nargs="+", default=[128]); A("--ticks", type=int, default=3200)
    A("--tier2", action="store_true"); A("--stdio", action="store_true"); A("--out", required=True)
    x = ap.parse_args()
    names = sorted(p.stem for p in (HERE / ("reflexes_tier2" if x.tier2 else "reflexes")).glob("*.py")) if x.reflex == "all" else x.reflex.split(",")
    res = {"hh": str(Path(x.hh).resolve()), "ticks": x.ticks, "tier": 2 if x.tier2 else 1, "runs": []}
    for name in names:
        for n in x.organs:
            rows = []
            for seed in x.seeds:
                r = (stdio if x.stdio else inproc)(x.hh, HERE / ("reflexes_composite" if name.startswith("composite") else "reflexes_tier2" if x.tier2 else "reflexes") / f"{name}.py", seed, n, x.ticks, x.tier2)
                rows.append(dict(r, reflex=name)); res["runs"].append(rows[-1])
            ph = [fmean(c) for c in zip(*(r["phases"] for r in rows))] if "phases" in rows[0] else []
            print(f"{name:11} N={n:<4} score {fmean(r['score'] for r in rows):.4f}  phases", *(f"{v:.3f}" for v in ph),
                  f" kept {fmean(r['kept_rate'] for r in rows):.3f}  wakes/run {fmean(sum(r['wakes'].values()) for r in rows):.0f}", flush=True)
            Path(x.out).write_text(json.dumps(res, indent=1) + "\n")
if __name__ == "__main__": main()
