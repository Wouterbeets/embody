"""Score several bodies in the kit's own world on chosen practice seeds, and compare them pairwise.

    four_way.py OUT FIRST_SEED PER_FAMILY NAME=BODY ...      the first body is the reference
    FIRST_SEED "dev" plays the track's standard practice trials.
"""
import json
import statistics
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))
import loop  # noqa: E402

out, first, n = Path(sys.argv[1]), sys.argv[2], int(sys.argv[3])
bodies = dict(a.split("=", 1) for a in sys.argv[4:])
spec = loop.read(loop.HERE / "kit/g1floor/track.json")
trials = loop.dev_trials(spec, n) if first == "dev" else [(f, int(first) + s) for f in spec["families"] for s in range(n)]
got = {}
for name, body in bodies.items():
    rec = loop.create(out / f"{name}.json", {"track": "g1-floor", "sha": loop.digest_of(body), "trials": loop.run_all(spec, body, trials, out / "logs" / name, 4)})
    got[name] = loop.read(rec)["trials"]
names = list(got)
for name in names:
    s = loop.summary(got[name])
    print(f"{name:8s} {s['mean']:.4f}", {k: round(v, 3) for k, v in s["by_family"].items()}, {k: round(v, 4) for k, v in s["guards"].items()}, "errors", s["errors"])
for i, a in enumerate(names):
    for b in names[i + 1:]:
        v = loop.decide(spec, got[a], got[b], 1)
        d = [y["score"] - x["score"] for x, y in zip(got[a], got[b])]
        print(f"{b} over {a}: {v['gain']:+.4f} se {statistics.stdev(d) / len(d) ** .5:.4f} p {v['p']:.4f}",
              {k: round(x, 4) for k, x in v["by_family"].items()}, "guards", {k: round(g["harm"], 4) for k, g in v["guards"].items()}, "|", "; ".join(v["against"]) or "would pass a first exam")
