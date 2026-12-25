#!/usr/bin/env python3
"""Play bodies on many trials at once and remember every result, so that no trial is played twice.

    score.py play  STORE BODY SEED0 N VARIANT[,VARIANT...]
    score.py final STORE BODY WOKEN_VARIANT [new|old]   the final scores of one body, see PLAN.md
"""
import gzip
import hashlib
import json
import os
import statistics
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import families  # noqa: E402

OLD = families.play.FAMILIES
LIMIT = 1800                    # seconds per trial. The minds were told ten minutes, but here many bodies share the processor
WORKERS = int(os.environ.get("WORKERS", 6))


def digest(body):
    h = hashlib.sha256()
    for p in sorted(Path(body).rglob("*")):
        if p.is_file() and "__pycache__" not in p.parts and p.suffix not in (".pyc", ".so"):
            h.update(f"{p.relative_to(body)}\0".encode() + p.read_bytes() + b"\0")
    return h.hexdigest()[:16]


def play(store, body, trials, full=()):
    """Results for (variant, seed) pairs, in order. Trials named in `full` also keep every message."""
    store = Path(store) / digest(body)
    store.mkdir(parents=True, exist_ok=True)

    def one(t):
        rec = store / f"{t[0]}-{t[1]}.json"
        whole = store / f"{t[0]}-{t[1]}.full.gz"
        if rec.exists() and (t not in full or whole.exists()):
            return json.loads(rec.read_text())
        start = time.monotonic()
        with tempfile.TemporaryDirectory() as d:
            log = whole if t in full else Path(d) / "log.jsonl"
            try:
                r = subprocess.run([sys.executable, str(HERE / "families.py"), str(body), t[0], str(t[1]), str(log)], capture_output=True, text=True, timeout=LIMIT)
            except subprocess.TimeoutExpired:
                got = {"score": 0., "falls": None, "crash": f"slower than {LIMIT} s"}
            else:
                got = json.loads(r.stdout.splitlines()[-1])         # a broken world must stop everything, not score zero
            if t not in full and log.exists():
                (store / f"{t[0]}-{t[1]}.jsonl.gz").write_bytes(gzip.compress(log.read_bytes()))
        got = dict(got, variant=t[0], seed=t[1], wall_s=round(time.monotonic() - start, 1))
        tmp = rec.with_suffix(f".{os.getpid()}.tmp")
        tmp.write_text(json.dumps(got))
        tmp.replace(rec)
        return got

    with ThreadPoolExecutor(WORKERS) as ex:
        return list(ex.map(one, trials))


def show(got):
    out = {}
    for v in dict.fromkeys(g["variant"] for g in got):
        g = [x for x in got if x["variant"] == v]
        out[v] = {"mean": round(statistics.fmean(x["score"] for x in g), 3), "falls": [x["falls"] for x in g], "scores": [round(x["score"], 3) for x in g]}
        if any("crash" in x for x in g):
            out[v]["crash"] = next(x["crash"] for x in g if "crash" in x)[-300:]
    return out


def final_trials(woken):
    family = woken.rsplit("-", 1)[0]
    return ([(woken, 300000 + i) for i in range(8)] + [(f"{family}-{s}", 400000 + 10 * k + i) for k, s in enumerate(families.SEALED) for i in range(4)]
            + [(f, 1000 * k + i) for k, f in enumerate(OLD, 1) for i in range(4)])


if __name__ == "__main__":
    a = sys.argv
    if a[1] == "play":
        got = play(a[2], a[3], [(v, s) for v in a[6].split(",") for s in range(int(a[4]), int(a[4]) + int(a[5]))])
    else:
        half = a[5] if len(a) > 5 else ""
        got = play(a[2], a[3], [t for t in final_trials(a[4]) if not half or (t[0] in OLD) == (half == "old")])
    for v, x in show(got).items():
        print(v, json.dumps(x), flush=True)
