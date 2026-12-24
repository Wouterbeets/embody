#!/usr/bin/env python3
"""Every attempt of a trial beside what really happened. Usage: attempts.py TRIAL.tgz|VISIT_DIR...   Reads the referee's notebook, which the body never sees."""
import gzip, io, json, math, sys, tarfile
from pathlib import Path


def files(p):
    p = Path(p)
    if p.is_dir():
        return {str(f.relative_to(p)): f.read_bytes() for f in p.rglob("*") if f.is_file() and "view" not in f.parts}
    with tarfile.open(p) as t:
        return {m.name.lstrip("./"): t.extractfile(m).read() for m in t.getmembers() if m.isfile()}


def lines(b):
    for l in b.decode().splitlines():
        try:
            yield json.loads(l)
        except ValueError:
            pass        # the last line of a visit that is still running


def attempts(p):
    f = files(p)
    ev = []
    for n in sorted(n for n in f if "archive/seg-" in n):
        ev += lines(gzip.decompress(f[n]) if n.endswith(".gz") else f[n])
    ev += lines(f.get("state/events.jsonl", b""))
    truth, target = list(lines(f.get("private/truth.jsonl", b""))), json.loads(f.get("private/target.json", b"{}"))
    out, start, frame, tick, miss = [], None, None, 0, None
    for e in ev:
        n, q = e["name"], e["payload"]
        tick = q.get("tick", tick) if isinstance(q, dict) else tick
        if n == "task.phase" and q["to"] == "ACT":
            start, frame = tick, q["frame"]
        elif n == "embody.result" and q["result"]["role"] == "attempt":
            out.append(dict(id=q["result"]["id"], kept=q["result"]["kept"], end=q["tick"], start=start or q["tick"], frame=frame))
        elif n in ("task.miss", "task.outcome", "task.change", "task.mind") and out:
            out[-1][n[5:]] = q
    for a in out:
        T = [t for t in truth if a["start"] <= t["tick"] <= a["end"] + 200]
        a["mine"] = max((abs(v) for t in T for v in t["mine"].values()), default=0)
        a["other"] = {}
        a["touch"] = {}
        for t in T:
            for n, v in t["other"].items():
                a["other"][n] = max(a["other"].get(n, 0), abs(v))
            for n in t["touch"]:
                a["touch"][n] = a["touch"].get(n, 0) + 1
    return target, out, truth


if __name__ == "__main__":
    for p in sys.argv[1:]:
        target, A, truth = attempts(p)
        H = target.get("handle") or [[0, 0, 0]]
        c = [round(sum(h[i] for h in H) / len(H), 3) for i in range(3)]
        print(f"== {Path(p).name if Path(p).is_file() else p}  {target.get('lang')}  target {target.get('fixture')} handle {c}  ticks {truth[-1]['tick'] if truth else 0}")
        for a in A:
            fr = a.get("miss", {}).get("frame") or a["frame"]
            off = [round(fr[i] - c[i], 3) for i in range(3)] if fr else None
            print(f"  {a['end']*.002:6.1f}s {a['id']:15} {'HELD' if a['kept'] else 'miss'} aim-target {off} target moved {a['mine']:.3f} others {({k[:28]: v for k, v in a['other'].items()})}",
                  "touch", {k.replace('_main_group', '')[:34]: v for k, v in sorted(a["touch"].items(), key=lambda x: -x[1])[:3]}, "| log", a.get("miss", {}).get("log"), a.get("outcome", ""), a.get("change", ""))
