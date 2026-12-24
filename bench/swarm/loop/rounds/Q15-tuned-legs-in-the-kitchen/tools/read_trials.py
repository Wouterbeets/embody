#!/usr/bin/env python3
"""Turn finished trials into measures, and compare two bodies pair by pair.

    read_trials.py OUT_DIR [--pair champion tuned] [--json measures.json]

A walk is the time between the previous result (or phase change) of the body and its own `nav_walk` result. Contact of arms and hands
is read from the world's per-tick contact log, which already leaves out robot-to-robot contact.
"""
import argparse
import gzip
import io
import json
import math
import statistics as st
import tarfile
from pathlib import Path

ARM = ("shoulder", "elbow", "wrist", "hand", "palm", "thumb", "index", "middle")
DT = 0.002


def events_of(files):
    names = sorted(n for n in files if "state/archive/" in n) + [n for n in files if n.endswith("state/events.jsonl")]
    for n in names:
        raw = files[n]
        for line in (gzip.decompress(raw) if n.endswith(".gz") else raw).decode().splitlines():
            yield json.loads(line)


def measure(tgz, receipt):
    with tarfile.open(tgz) as t:
        files = {m.name: t.extractfile(m).read() for m in t if m.isfile()}
    walks, mark, act_at, tick, pending = [], 0, None, 0, False
    for e in events_of(files):
        p = e.get("payload") or {}
        if e["name"] == "embody.result":
            tick, r = p["tick"], p["result"]
            if r["id"] == "nav_walk":
                walks.append((mark, tick, bool(r["kept"])))
            mark = tick
        elif e["name"] == "embody.summary":
            tick = p["tick"]
        elif e["name"] == "task.phase" and p.get("to") == "ACT" and act_at is None:
            act_at = tick       # the phase follows the result of the walk that reached the stance
    geoms = json.loads(next(v for n, v in files.items() if "private/geoms-" in n))
    arm = {g for g, (name, body, robot) in geoms.items() if robot and any(a in body.lower() for a in ARM)}
    walking = bytearray(200_000)
    for a, b, _ in walks:
        walking[a:b] = b"\1" * (b - a)
    touch, impulse, where = 0, 0.0, {}
    for line in io.StringIO(files["./private/contacts.tsv"].decode()):
        t, _, _, _, _, other, pairs = line.rstrip("\n").split("\t")
        if pairs == "-" or not walking[int(t)]:
            continue
        hits = [q for q in (x.split(":") for x in pairs.split(",")) if q[0] in arm]
        if hits:
            touch += 1
            impulse += float(other) * DT
            for g, h in hits:
                key = f"{geoms[g][1]} on {geoms[h][1]}"
                where[key] = where.get(key, 0) + 1
    path, last = 0.0, None
    for line in files["./history/ticks.jsonl"].decode().splitlines():
        h = json.loads(line)
        if last and walking[h["tick"]] and h["tick"] - last[0] == 50:
            path += math.dist(last[1][:2], h["pos"][:2])
        last = (h["tick"], h["pos"])
    hold = receipt["holds"].get(receipt["tasks"][0])
    return dict(held=int(bool(hold)), held_s=hold and round(hold["tick"] * DT, 2), stance_s=act_at and round(act_at * DT, 2),
                walks=len(walks), missed=sum(not k for *_, k in walks), walk_s=round(sum(b - a for a, b, _ in walks) * DT, 2), path_m=round(path, 2),
                first_walk_s=round((walks[0][1] - walks[0][0]) * DT, 2) if walks else None,
                touch_s=round(touch * DT, 2), touch_Ns=round(impulse, 1), touched=sorted(where.items(), key=lambda x: -x[1])[:3],
                falls=receipt["falls"], invalid=receipt["invalid"], reason=receipt["reason"])


def paired(name, a, b):
    d = [y[name] - x[name] for x, y in zip(a, b) if x[name] is not None and y[name] is not None]
    if len(d) < 2:
        return None
    return dict(n=len(d), mean=round(st.mean(d), 3), se=round(st.stdev(d) / len(d) ** .5, 3), median=round(st.median(d), 3), lower=sum(x < 0 for x in d), higher=sum(x > 0 for x in d))


NAMES = ("held", "held_s", "stance_s", "walk_s", "path_m", "walks", "missed", "touch_s", "touch_Ns", "falls", "invalid")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("out", type=Path)
    ap.add_argument("--pair", nargs=2, default=("champion", "tuned"))
    ap.add_argument("--json", type=Path)
    a = ap.parse_args()
    got = {}
    for f in sorted(a.out.glob("*.json")):
        j = json.loads(f.read_text())
        if "receipt" not in j or j["receipt"]["reason"].startswith("error"):
            print("unusable:", j["id"], j.get("no_scene", j.get("receipt", {}).get("reason", ""))[-200:])
            continue
        got[j["id"]] = dict(body=j["body"], kitchen=j["kitchen"], task=j["task"], rep=j["id"].rsplit("-r", 1)[1], **measure(f.with_suffix(".tgz"), j["receipt"]))
    for k, m in sorted(got.items(), key=lambda x: (x[1]["task"], x[1]["kitchen"], x[1]["body"], x[1]["rep"])):
        print(f"{m['task'][:14]:14} k{m['kitchen']:<3}{m['body']:10} r{m['rep']}", {n: m[n] for n in NAMES}, m["touched"][:1])
    if a.json:
        a.json.write_text(json.dumps(got, indent=0) + "\n")

    def table(title, keys):
        print(f"\n{title}: {len(keys)} pairs")
        A, B = [got[x] for x, _ in keys], [got[y] for _, y in keys]
        for n in NAMES:
            print(f"  {n:9}", "sums", round(sum(x[n] or 0 for x in A), 2), round(sum(x[n] or 0 for x in B), 2), "paired", paired(n, A, B))
    base, other = a.pair
    reps = [(k, k[:-1] + "2") for k in got if k.startswith(base + "-") and k.endswith("-r1") and k[:-1] + "2" in got]
    pairs = [(k, other + k[len(base):]) for k in got if k.startswith(base + "-") and k.endswith("-r1") and other + k[len(base):] in got]
    if reps:
        table(f"{base} against itself", reps)
    if pairs:
        table(f"{other} minus {base}", pairs)
        for t in sorted({got[x]["task"] for x, _ in pairs}):
            table(t, [p for p in pairs if got[p[0]]["task"] == t])


if __name__ == "__main__":
    main()
