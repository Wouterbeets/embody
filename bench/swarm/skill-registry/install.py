"""Fetch, check and install a skill, or take one out. Uses the harness's own gate and atomic swap (hypothesis-harness, hh/runner.py).

    python install.py add BODY NAME [--from https|disk]        prints a JSON line with what happened and how long each step took
"""
import argparse
import hashlib
import json
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

from pin import HERE, HH, PIN, REPO

sys.path.insert(0, str(HH))
from hh.runner import EMBODY_SRC, SELF_SRC, _gate, _promote
from hh.sandbox import bwrap_available

RAW = "https://raw.githubusercontent.com/wouterbeets/embody"
RATE, TRIP = 10e6 / 8, 0.05               # the link we assume when files come from disk: 10 Mbit/s, 50 ms per file


def new_body(root):
    """An empty body: the harness's two kernels and a reflex table with no skills."""
    body = Path(root) / "body"
    (body / "skills").mkdir(parents=True)
    for f in (EMBODY_SRC, SELF_SRC, HERE / "propose.py"):
        shutil.copy2(f, body / f.name)
    return body


def fetch(card, to, source, swap=None, pace=False):
    """Bring the files of a card and compare their checksums. Returns seconds. `swap` replaces files, for the broken-package trials."""
    t0, wire = time.monotonic(), 0.0
    for f in card["files"]:
        name = Path(f["path"]).name
        if swap and name in swap:
            data = Path(swap[name]).read_bytes()
        elif source == "https":
            data = urllib.request.urlopen(f"{RAW}/{f['commit']}/{f['path']}", timeout=30).read()
        else:
            data = ((REPO if f["commit"] == "science" else PIN) / f["path"]).read_bytes()
        wire += TRIP + len(data) / RATE if source == "disk" else 0
        if hashlib.sha256(data).hexdigest() != f["sha256"]:
            raise ValueError(f"checksum of {name} is not the one on the card")
        (to / name).write_bytes(data)
    if pace:
        time.sleep(wire)
        wire = 0.0
    return time.monotonic() - t0 + wire


def bench(folder, name, start):
    cmd = [sys.executable, str(HERE / "bench.py"), str(folder), name, json.dumps(start)]
    if bwrap_available():
        cmd = ["bwrap", "--ro-bind", "/", "/", "--dev", "/dev", "--proc", "/proc", "--unshare-all", "--die-with-parent", *cmd]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
    return r.returncode == 0, "ok" if r.returncode == 0 else (r.stderr.strip().splitlines() or ["bench failed"])[-1][:200]


def add(body, name, card, source="disk", swap=None, pace=False):
    """Download -> checksum -> bench -> gate -> atomic swap. The live body is untouched until the last step."""
    body, out = Path(body), {"skill": name, "ok": False}
    stage = body.parent / "try"
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(body, stage, ignore=shutil.ignore_patterns("__pycache__"))
    here = stage / "skills" / name
    here.mkdir()
    start = {"up": name != "get-up", "calm": False, "ready": True, "goal": False, "line": False}
    try:
        out["download_s"] = fetch(card, here, source, swap, pace)
    except (ValueError, OSError) as e:
        return {**out, "stage": "checksum", "why": str(e)}
    for f in here.glob("*.py"):
        try:
            compile(f.read_text(), f.name, "exec")
        except SyntaxError as e:
            return {**out, "stage": "gate", "why": f"syntax error in {f.name}: {e}"}
    t0 = time.monotonic()
    ok, why = bench(here, name, start)
    out["bench_s"] = time.monotonic() - t0
    if not ok:
        return {**out, "stage": "bench", "why": why}
    t0 = time.monotonic()
    packet = {"reason": "empty", "state": start, "result": None, "me": {"last": None, "sent": None, "open": None, "scores": {}}, "recent": []}
    ok, why = _gate(stage, body, packet, use_bwrap=bwrap_available(), timeout_s=10.0)
    out["gate_s"] = time.monotonic() - t0
    if not ok:
        return {**out, "stage": "gate", "why": why}
    t0 = time.monotonic()
    _promote(stage, body)
    return {**out, "ok": True, "swap_s": time.monotonic() - t0}


def remove(body, name):
    """Take a skill out with the same atomic swap."""
    body = Path(body)
    stage = body.parent / "try"
    shutil.rmtree(stage, ignore_errors=True)
    shutil.copytree(body, stage, ignore=shutil.ignore_patterns("__pycache__"))
    shutil.rmtree(stage / "skills" / name)
    _promote(stage, body)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("what", choices=["add", "new"]); ap.add_argument("body"); ap.add_argument("name", nargs="?"); ap.add_argument("--from", dest="source", default="disk")
    ap.add_argument("--pace", action="store_true", help="wait as long as the assumed link would take")
    a = ap.parse_args()
    if a.what == "new":
        print(new_body(a.body))
    else:
        print(json.dumps(add(a.body, a.name, json.loads((HERE / "registry/index.json").read_text())[a.name], a.source, pace=a.pace)))
