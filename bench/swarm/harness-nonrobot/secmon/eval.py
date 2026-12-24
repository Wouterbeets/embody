#!/usr/bin/env python3
"""Run a list of arms interleaved seed by seed (so machine load hits every arm alike) and write one JSON per arm.
  eval.py SUITE SEEDS   suites: unpaced latency paced long fix"""
import json, os, statistics as st, subprocess, sys, tempfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
H = Path(__file__).resolve().parent
hh = lambda v: ["--hh", str(H.parent / f"wt-{v}")]
S = {}
for sla in ("5", "0.5"):
    for r, m in (("stage1", "none"), ("stage1:once", "none"), ("stage1:ignore", "none"), ("stage2:once", "none"), ("stage3", "none"),
                 ("stage1", "evidence"), ("stage1", "eager"), ("stage1", "evidence-noledger")):
        S.setdefault("unpaced", {})[f"unpaced_sla{sla}_{r.replace(':', '-')}_{m}"] = hh("base") + ["--reflex", r, "--mind", m, "--sla", sla]
for r in ("none", "naive", "compete", "competewant"):
    S["unpaced"][f"unpaced_sla5_stage4-{r}_none"] = hh("base") + ["--reflex", f"stage4:{r}", "--mind", "none", "--sla", "5"]
for v in ("base", "notimer", "actfirst", "fast"):
    for r in ("stage4", "stage4:noreissue"):
        for bw in ([], ["--bwrap"]):
            S.setdefault("latency", {})[f"latency_{v}_{r.replace(':', '-')}{'_bwrap' if bw else ''}"] = hh(v) + ["--reflex", r, "--mind", "none"] + bw
for v, r in (("base", "stage1"), ("base", "stage1:lagsafe"), ("async", "stage1"), ("async", "stage1:lagsafe")):
    S.setdefault("paced", {})[f"paced_{v}_{r.replace(':', '-')}"] = hh(v) + ["--reflex", r, "--sla", "5", "--rate", "100", "--delay", "3"] + (["--hh-arg=--async-wake"] if v == "async" else [])
for v in ("base", "tail", "all"):
    S.setdefault("long", {})[f"long_{v}"] = hh(v) + ["--sla", "5", "--steps", "5400", "--schedule", "campaigns"]
for v in ("base", "notimer", "actfirst", "fast"):
    S.setdefault("fix", {})[f"fix_{v}_evidence_sla0.5"] = hh(v) + ["--mind", "evidence", "--sla", "0.5"]
S["fix"]["fix_base_evidence_sla5_bwrap"] = hh("base") + ["--mind", "evidence", "--sla", "5", "--bwrap"]
suite, seeds = sys.argv[1], sys.argv[2]
lo, hi = (int(x) for x in seeds.split("-"))
only = sys.argv[3:]
arms = {k: v for k, v in S[suite].items() if not only or k in only}
def run(k, s):
    f = tempfile.mktemp()
    subprocess.run([sys.executable, str(H / "run_bench.py"), *arms[k], "--seeds", str(s), "--out", f], check=True, stdout=subprocess.DEVNULL)
    d = json.load(open(f)); os.unlink(f)
    p = H / "results" / f"{k}.json"
    old = json.load(open(p)) if p.exists() else {"config": d["config"], "rows": []}
    d["rows"][0]["loadavg"] = d["config"]["loadavg"][0]
    old["rows"] = sorted([r for r in old["rows"] if r["seed"] != s] + d["rows"], key=lambda r: r["seed"])
    p.write_text(json.dumps(old, indent=1) + "\n")
for s in range(lo, hi + 1):
    if suite == "paced":
        with ThreadPoolExecutor(2) as ex: list(ex.map(lambda k: run(k, s), arms))
    else:
        for k in arms: run(k, s)
    print("seed", s, "done", flush=True)
