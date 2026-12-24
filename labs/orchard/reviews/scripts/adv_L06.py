"""Is F's gain active choice, or slow poses, or just escape from old observations? Factorial of probes x solver.
Usage: python3 -I -B adv_L06.py KIT BLOCKS. The arms' own code picks and fits; only the combination is new."""
import os, random, statistics as S, sys
from multiprocessing import Pool
K, N = sys.argv[1], int(sys.argv[2])
sys.path[:0] = [K, K + "/public", K + "/studies", os.path.dirname(os.path.abspath(__file__))]
import L06 as m
from common import seed, show
R = list(m.REGIMES)
def still(i, obs, r): return m.pose_in_box(r), list(m.STILL)
def corners(i, obs, r): return [h + r.choice((-1, 1)) * d for h, d in zip(m.HOME, m.HALF)], list(m.STILL)
def mixed(i, obs, r):     # F's own candidate pool, first candidate taken instead of the best
    o = [(m.pose_in_box(r), m.glide(r, r.choice((0.0, 1.0, 2.0)))) for _ in range(16)]; return o[0]
PROBES = {"random": m.random_poses, "still": still, "corners": corners, "F pool, no choice": mixed, "F": m.informative}
SOLVERS = {"pooled": lambda o: m.estimate(o), "drop 3": lambda o: m.estimate(o[3:]), "drop 6": lambda o: m.estimate(o[6:])}
def job(a):
    probe, g, s = a; out = {}
    solvers = dict(SOLVERS, **({"G": lambda o: m.estimate(o, True)} if probe == "random" else {}))
    speed = []
    acc = {k: dict(hit=0, err=0.0, right=0, plain=0) for k in solvers}
    for n, kind in enumerate(m.KINDS):
        es = s * 64 + n; w = m.World(kind, m.REGIMES[g], es); r = random.Random(es ^ 0x5EED); obs = []
        for i in range(m.N_OBS): obs.append(w.probe(*PROBES[probe](i, obs, r)))
        speed += [m.math.sqrt(sum(x * x for x in o["v"]) / 7) / m.SPEED for o in obs]
        truth = (max(m.shift_of(w.s), m.shift_of(w.a)) > .015, m.math.hypot(*w.w) > .015)
        for k, f in solvers.items():
            est = f(obs)
            for t in w.targets:
                d = w.miss_distance(m.plan(est, t)[0], t); acc[k]["hit"] += d <= m.TOL; acc[k]["err"] += min(m.CAP, d)
                if not kind.startswith("twin"): acc[k]["plain"] += d <= m.TOL
            if not kind.startswith("twin"): acc[k]["right"] += m.verdict(est) == truth
    return [(f"{probe} / {k}", g, s, v["hit"] / 96, 1000 * v["err"] / 96, v["right"], v["plain"] / 72, S.fmean(speed)) for k, v in acc.items()]
if __name__ == "__main__":
    with Pool(int(os.environ.get("N", 4))) as p: res = [x for y in p.map(job, [(a, g, seed("L06", "factorial", g, i)) for a in reversed(PROBES) for g in R for i in range(N)], 1) for x in y]
    d = {}
    for a, g, s, *v in res: d.setdefault(a, {}).setdefault(g, []).append(v)
    b = "random / pooled"
    print("score minus baseline (random / pooled)")
    for a in d:
        q = {g: [x[0] - y[0] for x, y in zip(d[a][g], d[b][g])] for g in R}
        print(f"{a:28}", " | ".join(f"{S.fmean(x[0] for x in d[a][g]):.3f} {show(q[g])}" for g in R), f"| mean {S.fmean(S.fmean(v) for v in q.values()):+.3f}",
              "| err mm", " ".join(f"{S.fmean(x[1]-y[1] for x, y in zip(d[a][g], d[b][g])):+.1f}" for g in R), "| calls", " ".join(f"{S.fmean(x[2]-y[2] for x, y in zip(d[a][g], d[b][g])):+.2f}" for g in R), f"| speed {S.fmean(x[4] for g in R for x in d[a][g]):.2f}")
    print("\nF probes minus other probes, same solver")
    for k in SOLVERS:
        for o in ("random", "still", "corners", "F pool, no choice"):
            q = {g: [x[0] - y[0] for x, y in zip(d[f"F / {k}"][g], d[f"{o} / {k}"][g])] for g in R}
            print(f"{k:7} F - {o:18}", " | ".join(show(v) for v in q.values()), f"| mean {show([z for v in q.values() for z in v])}")
    r = random.Random(1)
    for a in ("random / G", "F / pooled"):
        ok = 0
        for _ in range(4000):
            good, ms, wl = True, [], 0
            for g in R:
                z = [[x - y for x, y in zip(d[a][g][i], d[b][g][i])] for i in r.choices(range(N), k=12)]
                ms.append(S.fmean(x[0] for x in z)); wl += sum(x[0] > 0 for x in z) > sum(x[0] < 0 for x in z)
                good &= ms[-1] >= 0 and S.fmean(x[1] for x in z) <= .5 and S.fmean(x[2] for x in z) >= -.5
            ok += good and S.fmean(ms) >= .03 and wl >= 2
        print("P(numeric marks met in 12 blocks per regime)", a, ok / 4000)
