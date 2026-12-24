"""L12 adversarial review. usage: adv_L12.py STUDY_DIR pretune|fresh|rules|plant PROCS [pretuned.json]
A policy is fitted once per seed on the training world (which all regimes share) and scored in every regime on 200 unseen episodes.
pretune: hand-development stand-in. Long searches on the training world only, giving each rule family a good starting point.
fresh: delivered rule, D, E. rules: rules started from those points, at the study's 1,200 episode budget. plant: refit in altered plants."""
import sys, json, math, random, statistics as st, time
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L12 as M
MODE = sys.argv[2]; R = list(M.WORLDS); PRE = sys.argv[4] if len(sys.argv) > 4 else None
def rich(p):
    """The simple rule plus load x lean, cue x vibration, and its own brace threshold when the foot is free."""
    a, b, c, d, lx, cv, fm, ts, tb, tbf, tf, tz = p
    def policy(o):
        z = o[0] + a * o[1] + b * o[4] + c * o[5] + d * o[6] + lx * o[4] * o[0] + cv * o[5] * o[6]
        if o[2] > fm:
            if z > tf: return M.STOP
            if z > ts: return M.STEP
            return M.BRACE if z > tbf else M.CONTINUE
        if z > tz: return M.STOP
        return M.BRACE if z > tb else M.CONTINUE
    return policy
s, w = M.RULE_START, M.RULE_WIDTH
FAM = {"simple": (M.rule, s, w), "rich": (rich, [*s[:4], 0., 0., s[4], s[5], s[6], s[6], s[7], s[8]], [*w[:4], .15, .15, w[4], w[5], w[6], w[6], w[7], w[8]])}
def pretune(a):
    fam, k = a; build, start, width = FAM[fam]; r = random.Random(f"rev-pre-{fam}-{k}"); m, sd = list(start), [1.3 * x for x in width]; n = 0
    for rnd in range(9):
        eps = [M.draw(f"rev-pre-{k}/{n+i}", M.TRAIN) for i in range(120)]; n += 120
        C = [m] + [[r.gauss(x, d) for x, d in zip(m, sd)] for _ in range(23)]
        E = [C[i] for _, i in sorted((-sum(M.utility(M.rollout(e, build(c))) for e in eps), i) for i, c in enumerate(C))[:6]]
        m = [.2 * x + .8 * st.fmean(c[j] for c in E) for j, x in enumerate(m)]; sd = [.3 * d + .7 * st.pstdev([c[j] for c in E]) for j, d in enumerate(sd)]
    v = st.fmean(M.utility(M.rollout(M.draw(f"rev-preval/{i}", M.TRAIN), build(m))) for i in range(2500)); return fam, v, m
def policies(seed):
    if MODE == "rules":
        P = json.load(open(PRE)); o = {"rule": M.learn("base", seed)[0], "E": M.learn("E", seed)[0]}
        for f, (build, _, width) in FAM.items():
            m = P[f]; o[f + ", pretuned, fixed"] = build(m); o[f + ", pretuned + 1,200"] = build(M.tune(build, m, [.4 * x for x in width], seed, 0, M.BUDGET))
        return o
    return {n: M.learn(k, seed)[0] for n, k in (("rule", "base"), ("D", "D"), ("E", "E")) if not (MODE == "plant" and n == "D")}
PLANT = {"as delivered": {}, "brace absorbs nothing": {"TRANSMIT": (1., 1., 1., 1.)}, "smaller bumps": {"KICK": .7}, "weak step (0.35)": {"PATCH": .35}}
KEEP = {"TRANSMIT": M.TRANSMIT, "KICK": M.KICK}
def job(a):
    v, i = a
    for k, x in {**KEEP, **PLANT[v]}.items(): setattr(M, k, x)
    M.fit_outcomes.cache_clear(); seed = f"rev-L12-{MODE}-{i}"; o = {}
    for n, p in policies(seed).items():
        for r in R:
            W = M.test(p, M.WORLDS[r], f"{seed}/{r}"); o[f"{n}|{r}"] = (sum(map(M.utility, W)) / 200, sum(x.fallen for x in W) / 200, sum(x.stumbles for x in W) / 200)
    return v, o
def show(X, tag=""):
    N = list(dict.fromkeys(k.split("|")[0] for k in X[0]))
    for n in N:
        d = [[o[f"{n}|{r}"][0] - o[f"rule|{r}"][0] for o in X] for r in R]; al = [st.fmean(z) for z in zip(*d)]; q = len(X) ** .5
        print(f"{tag}{n:28} score", *(f"{st.fmean(o[f'{n}|{r}'][0] for o in X):.3f}" for r in R), "| vs rule", *(f"{st.fmean(z):+.3f}({st.stdev(z)/q:.3f})" for z in d), f"mean {st.fmean(al):+.4f} (se {st.stdev(al)/q:.4f}) | falls", *(f"{st.fmean(o[f'{n}|{r}'][1] for o in X):.3f}" for r in R), "| stumbles", *(f"{st.fmean(o[f'{n}|{r}'][2] for o in X):.3f}" for r in R), flush=True)
def compare(X, a, b):
    d = [st.fmean(o[f"{a}|{r}"][0] - o[f"{b}|{r}"][0] for r in R) for o in X]; print(f"{a} minus {b}: {st.fmean(d):+.4f} (se {st.stdev(d)/len(d)**.5:.4f})", *(f"{st.fmean(o[f'{a}|{r}'][0]-o[f'{b}|{r}'][0] for o in X):+.3f}" for r in R))
if __name__ == "__main__":
    t0 = time.time()
    with Pool(int(sys.argv[3])) as p:
        if MODE == "pretune":
            Y = p.map(pretune, [(f, k) for f in FAM for k in range(4)], 1); print(*Y, sep="\n"); json.dump({f: max(y for y in Y if y[0] == f)[2] for f in FAM}, open(PRE, "w"))
        else:
            n = {"fresh": 72, "rules": 40, "plant": 12}[MODE]; V = [v for v in PLANT if "PATCH" not in PLANT[v]] if MODE == "plant" else ["as delivered"]
            Z = p.map(job, [(v, i) for v in V for i in range(n)], 1)
            for v in V: show([o for u, o in Z if u == v], v + ": " if MODE == "plant" else "")
            X = [o for _, o in Z]
            if MODE == "rules":
                for f in FAM: compare(X, "E", f + ", pretuned + 1,200"); compare(X, "E", f + ", pretuned, fixed")
            if MODE == "fresh":
                compare(X, "E", "D"); g = random.Random(1); T = {}; N = 10000
                for _ in range(N):
                    S = {r: g.sample(X, 12) for r in R}; f = lambda j: [st.fmean(o[f"E|{r}"][j] - o[f"rule|{r}"][j] for o in S[r]) for r in R]; e = f(0)
                    c = dict(mean=st.fmean(e) >= .02, floor=min(e) >= -.02, falls=max(f(1)) <= .02, stumbles=max(f(2)) <= .25, wins=sum(o[f"E|{r}"][0] > o[f"rule|{r}"][0] for r in R for o in S[r]) >= 24); c["ALL"] = all(c.values())
                    for k, v in c.items(): T[k] = T.get(k, 0) + v / N
                print("E, P(met) in a 12-block confirmation:", {k: round(v, 3) for k, v in T.items()})
    print("wall", round(time.time() - t0))
