#!/usr/bin/env python3
"""How alike are the bodies? alike.py code BODY_DIR ... | alike.py gait LOG_DIR ...     Standard library only.

code: for each pair, the share of the smaller body's 8-token runs that the other has too. Comments, docstrings and names are removed, numbers and operators stay.
gait: from scored logs (a state every 0.1 s), what the body does before trouble starts at 10 s: pelvis height, speed, seconds per step.
"""
import gzip
import json
import math
import re
import statistics as st
import sys
from pathlib import Path

WORDS = set("if else for while return def class in not and or import from as with try except lambda static double int float void const struct break continue None True False".split())


def runs(folder, n=8):
    out = set()
    for p in sorted(Path(folder).rglob("*")):
        if p.suffix not in (".py", ".c", ".h"):
            continue
        text = re.sub(r'/\*.*?\*/|"""(?:.|\n)*?"""', " ", p.read_text(), flags=re.S)
        text = re.sub(r"//[^\n]*" if p.suffix != ".py" else r"#[^\n]*", " ", text)
        toks = [t if t in WORDS or not re.match(r"[A-Za-z_]", t) else "v" for t in re.findall(r"[A-Za-z_]\w*|\d*\.?\d+(?:[eE][-+]?\d+)?|[^\w\s]", text)]
        out |= {tuple(toks[i:i + n]) for i in range(len(toks) - n + 1)}
    return out


def code(*folders):
    got = {Path(f).name: runs(f) for f in folders}
    share = {(a, b): len(got[a] & got[b]) / min(len(got[a]), len(got[b])) for a in got for b in got if a < b}
    arm = {b: b.rsplit("-", 1)[0] for b in got}
    groups = {}
    for (a, b), x in share.items():
        groups.setdefault(tuple(sorted((arm[a], arm[b]))), []).append(x)
    print("| Pair | Pairs | Median share | Lowest | Highest |\n|---|---:|---:|---:|---:|")
    for (a, b), v in sorted(groups.items()):
        print(f"| {a} and {b} | {len(v)} | {st.median(v):.2f} | {min(v):.2f} | {max(v):.2f} |")


def gait(*folders):
    print("| Body | Pelvis height, m | Speed, m/s | Seconds per step |\n|---|---:|---:|---:|")
    for d in folders:
        z, v, steps = [], [], []
        for p in sorted(Path(d).glob("*.gz")):
            rows = [json.loads(x) for x in gzip.open(p, "rt")]
            s = [r["state"] for r in rows if "state" in r and 4 <= r["t"] < 10]
            if len(s) < 60 or any(x["status"] != "ok" for x in s):
                continue
            z += [x["z"] for x in s]
            v += [math.hypot(x["vx"], x["vy"]) for x in s]
            single = [x["contact"] for x in s if sum(x["contact"]) == 1]
            steps.append(6 / max(1, sum(a != b for a, b in zip(single, single[1:]))))
        print(f"| {Path(d).name} | {st.fmean(z):.3f} | {st.fmean(v):.2f} | {st.median(steps):.2f} |" if z else f"| {Path(d).name} | never 6 s upright | | |")


if __name__ == "__main__":
    {"code": code, "gait": gait}[sys.argv[1]](*sys.argv[2:])
