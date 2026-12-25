#!/usr/bin/env python3
"""The last comparison, in the kit's own world: final.py OUT.jsonl SET NAME=BODY... Table: final.py OUT.jsonl

SET is `standard` (seeds 1 to 20 per family) or `fresh` (20 per family from 500,000 to 999,999, drawn once by the system's random source and kept beside OUT). Finished trials are kept.
"""
import json
import random
import shutil
import statistics as st
import sys
import tempfile
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

sys.path.append(str(Path(__file__).resolve().parents[2] / "Q24-stand-up-with-late-senses" / "tools"))
from run import floor, play  # noqa: E402


def trials(out, which):
    if which == "standard":
        return [(f, s) for s in range(1, 21) for f in floor.FAMILIES]
    kept = out.with_name("fresh-seeds.json")
    if not kept.exists():
        kept.write_text(json.dumps([(f, random.SystemRandom().randrange(500_000, 1_000_000)) for _ in range(20) for f in floor.FAMILIES]))
    return [tuple(x) for x in json.loads(kept.read_text())]


def table(rows):
    fams, names = floor.FAMILIES, list(dict.fromkeys(r["name"] for r in rows))
    mean = lambda x: f"{st.fmean(x):.3f}"       # noqa: E731
    for which in ("standard", "fresh"):
        by = {n: {(r["family"], r["seed"]): r for r in rows if r["name"] == n and r["set"] == which} for n in names}
        keys = set.intersection(*(set(b) for b in by.values()))
        if not keys:
            continue
        print(f"\n| {len(keys)} {which} trials | " + " | ".join(fams) + " | mean | falls | up at, s | sway | effort |\n|---|" + "---:|" * (len(fams) + 5))
        for n in names:
            b = {k: by[n][k] for k in keys}
            g = [r["guards"] for r in b.values()]
            print(f"| {n} | " + " | ".join(mean(r["score"] for k, r in b.items() if k[0] == f) for f in fams)
                  + f" | **{mean(r['score'] for r in b.values())}** | {sum(x['falls'] for x in g)} | {st.fmean(x['stand_s'] for x in g):.2f} | {st.fmean(x['sway'] for x in g):.2f} | {st.fmean(x['effort'] for x in g):.4f} |")
        new = by[names[-1]]
        for n in names[:-1]:
            d = {k: new[k]["score"] - by[n][k]["score"] for k in keys}
            pm = lambda x: f"{st.fmean(x):+.3f} ± {st.stdev(x) / len(x) ** .5:.3f}"       # noqa: E731
            print(f"| {names[-1]} - {n} | " + " | ".join(pm([v for k, v in d.items() if k[0] == f]) for f in fams) + f" | **{pm(list(d.values()))}** | | | | |")


def main():
    out, *rest = sys.argv[1:]
    out = Path(out)
    rows = [json.loads(x) for x in out.read_text().splitlines()] if out.exists() else []
    if not rest:
        return table(rows)
    which, bodies = rest[0], [b.partition("=")[::2] for b in rest[1:]]
    done, tmp, jobs = {(r["name"], r["set"], r["family"], r["seed"]) for r in rows}, Path(tempfile.mkdtemp(prefix="final-")), []
    for name, src in bodies:
        shutil.copytree(src, tmp / name, ignore=shutil.ignore_patterns("__pycache__", "*.so"))
    jobs = [(n, str(tmp / n), f, s, floor.EPISODE_S, 0.) for f, s in trials(out, which) for n, _ in bodies if (n, which, f, s) not in done]
    with ProcessPoolExecutor(4) as ex, out.open("a") as fh:
        for r in ex.map(play, jobs):
            fh.write(json.dumps({"set": which, **r}) + "\n")
            fh.flush()


if __name__ == "__main__":
    main()
