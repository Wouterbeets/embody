"""Gate each edit as the harness does, then run it for the next 100 steps of the same robot (three fresh noise draws)."""
import importlib.util, json, os, random, statistics as S, sys
from pathlib import Path
sys.path.insert(0, "/home/user/swarm/versions/short")
from hh.runner import _gate
H = Path(__file__).parent; key = json.load(open("/tmp/drift_key.json")); rows = []
def load(p, name):
    s = importlib.util.spec_from_file_location(name, p); m = importlib.util.module_from_spec(s); s.loader.exec_module(m); return m
def drive(body, world, w, draw):
    r = random.Random(draw); o = [0.0] * 29; me = w["me"]; bad = 0; worst = 0
    t0 = w["state"]["t"]; st = w["state"]
    for t in range(t0, t0 + 100):
        p = body.propose(st, me)["true"]["act"]; o = p["offset"]
        res = [b + r.gauss(0, .008) - x for b, x in zip(world.truth(t + 1), o)]
        st = dict(st, t=t + 1, residual=res); me = dict(me, sent=p)
        m = max(map(abs, res)); worst = max(worst, m); bad += m > .07
    return bad, worst
for d in sorted((H / "run").iterdir()):
    if not (d / "t1").exists(): continue
    k = key[d.name]; os.environ["DRIFT_SEED"] = str(k["seed"]); world = load(H / "world.py", "w" + d.name)
    w = json.load(open(d / "wake_0001.json")); ok, msg = _gate(d / "try", H / "body", w, use_bwrap=True, timeout_s=5)
    runs = [drive(load(d / "try/propose.py", f"b{d.name}{n}"), world, w, n) for n in range(3)]
    rows.append(dict(trial=d.name, **k, answer_s=round(float((d / "t1").read_text()) - float((d / "t0").read_text()), 1), gate=ok, missed_of_300=sum(b for b, _ in runs), worst=round(max(x for _, x in runs), 3)))
    print(rows[-1])
base = [drive(load(H / "body/propose.py", "base"), world, w, 0)]; print("unedited body", base)
for p in ("long", "short"):
    v = [r["answer_s"] for r in rows if r["prompt"] == p]; print(p, len(v), "mean", round(S.mean(v), 1), sorted(v))
json.dump(rows, open("/home/user/swarm/benches/unitree_g1_hard/results/drift_trials.json", "w"), indent=1)
