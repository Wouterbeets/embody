"""L10 adversarial review. usage: adv_L10.py STUDY_DIR fresh|cueworld|filter
fresh: all arms on new blocks, chance of meeting the pass mark. cueworld: cue quality drawn per episode, base/E/G/H retuned there with equal search.
filter: a Bayes filter that knows the generator's form (not the truth), same information: how much was there to win?"""
import sys, math, random, statistics as st, time
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L10 as S
MODE = sys.argv[2]; R = S.REGIMES; ARMS = ["base", *"ABCDEFGH"]
def report(D):  # D[arm][regime] = list of paired block differences
    for a, d in D.items():
        se = sum(st.variance(d[r]) / len(d[r]) for r in R) ** .5 / 3
        print(f"{a:22}", *(f"{r[:6]} {1000*st.mean(d[r]):+.1f}" for r in R), f"mean {1000*st.mean(st.mean(d[r]) for r in R):+.2f} se {1000*se:.2f} (x1000)", flush=True)
def fresh(a):
    r, b = a; W = S.worlds(r, f"rev-L10-fresh-{r}-{b}")
    return a, {m: S.summarise([S.play(w, S.make_policy(m)) for w in W]) for m in ARMS}
def do_fresh(p):
    n = 60; X = p.map(fresh, [(r, b) for r in R for b in range(n)], 2); rng = random.Random(4)
    report({m: {r: [o[m]["score"] - o["base"]["score"] for (q, _), o in X if q == r] for r in R} for m in ARMS[1:]})
    for m in "GHE":
        V = {r: [(o[m]["score"] - o["base"]["score"], *(o[m]["metrics"][k] - o["base"]["metrics"][k] for k in ("withheld_good", "attempted_bad"))) for (q, _), o in X if q == r] for r in R}
        T = [0, 0, 0]
        for _ in range(5000):
            s = {r: rng.sample(V[r], 12) for r in R}; T[0] += st.fmean(st.fmean(x[0] for x in s[r]) for r in R) >= .01
            T[1] += max(st.fmean(x[1] for x in s[r]) for r in R) <= .03; T[2] += max(st.fmean(x[2] for x in s[r]) for r in R[1:]) <= .05
        print(m, "P(mean>=.010), P(withheld ok), P(attempted_bad ok):", [t / 5000 for t in T])
# ---- cue quality random per episode ----
def cworlds(r, seed, n):
    g = random.Random(seed); return [S.make_world(r, g, cue_accuracy=g.uniform(.5, 1)) for _ in range(n)]
def u(a, b): return lambda r: round(r.uniform(a, b), 3)
def lu(a, b): return lambda r: round(math.exp(r.uniform(math.log(a), math.log(b))), 4)
def pick(*x): return lambda r: r.choice(x)
SH = dict(threshold=u(.02, .7), cool=pick(2, 3, 5, 8, 12, 18, 27, 40), backoff=pick(1.0, 1.5, 2.0, 3.0)); EW = dict(rate=lu(.03, .6), boost=pick(0., .4, .6, .8))
SPACE = {"base": {**EW, **SH}, "E": {**EW, **SH}, "G": SH, "H": {**EW, "threshold": SH["threshold"], "debounce": pick(1, 2, 3, 4, 5, 6)}}
if MODE == "cueworld":
    T1 = {r: cworlds(r, "rev-c1-" + r, 60) for r in R}; T2 = {r: cworlds(r, "rev-c2-" + r, 200) for r in R}
def fit():
    rng = random.Random("rev-log"); X, Y = [], []
    for r in R:
        for _, cues, kept in T1[r]:
            pol, f = S.make_policy("base"), S.Forecast([])
            for t, (cue, ok) in enumerate(zip(cues, kept)):
                f.cue = cue; go = pol.act(cue) or t < S.WARM or rng.random() < .1
                if go: X.append(f.features()); Y.append(ok); f.learn(ok, False)
                else: f.idle()
                pol.learn(cue, go, ok if go else None)
    import numpy as np
    X, Y = np.array(X), np.array(Y, float); w = np.zeros(7)
    for _ in range(12):
        q = 1 / (1 + np.exp(-X @ w)); w += np.linalg.solve((X * (q * (1 - q))[:, None]).T @ X + .01 * np.eye(7), X.T @ (Y - q) - .01 * w)
    return [float(x) for x in w]
def tryit(a):
    m, p, w, big = a; T = T2 if big else T1
    return st.fmean(st.fmean(S.play(x, S.make_policy(m, p, w))[0] for x in T[r]) for r in R), a
def final(a):
    r, b, C = a; W = cworlds(r, f"rev-c3-{r}-{b}", 60)
    v = {k: st.fmean(S.play(x, S.make_policy(m, p, w))[0] for x in W) for k, (m, p, w) in C.items()}; return r, {k: v[k] - v["base"] for k in v if k != "base"}
def do_cue(p):
    w = fit(); print("G refitted weights", [round(x, 2) for x in w]); C = {}
    for m in SPACE:
        g = random.Random("rev-cfg-" + m); first = sorted(p.map(tryit, [(m, {k: f(g) for k, f in SPACE[m].items()}, w if m == "G" else None, 0) for _ in range(96)], 4), key=lambda x: -x[0])[:7]
        old = (m, S.PARAMS[m], w if m == "G" else None, 1)
        best = max(p.map(tryit, [(*a[:3], 1) for _, a in first] + [old], 1), key=lambda x: x[0])[1]; C[m] = best[:3]; print(m, "retuned:", best[1], flush=True)
    X = p.map(final, [(r, b, C) for r in R for b in range(24)], 2); report({m: {r: [d[m] for q, d in X if q == r] for r in R} for m in "EGH"})
# ---- Bayes filter, numpy over a batch of episodes ----
def filt(a):
    import numpy as np
    r, b, n, th, cool = a; W = S.worlds(r, f"rev-L10-filter-{r}-{b}", n)
    G = [.69, .76, .84, .91]; B = [.08, .15, .22]; hc = 1 / 25; h1, h2 = 1 / 75, 1 / 100
    # states: kind 0 clean,1 alternating,2/3/4 reversal before/during/after; context 0/1
    pr = np.zeros((5, 2, len(G), len(B)))
    for k in range(5):
        for c in range(2):
            pr[k, c] = [[y if k == 3 or (k == 1 and c) else x for y in B] for x in G]
    kept = np.array([w[2] for w in W]); cues = np.array([w[1] for w in W]); P = np.zeros((n, *pr.shape)); P[:, :3, 0] = 1 / 36
    last = np.zeros(n, int); gain = np.zeros(n)
    for t in range(S.WARM + S.STEPS):
        if t > S.WARM:
            P = P * (1 - hc) + P[:, :, ::-1] * hc
            if t >= S.WARM + 30:
                a1, a2 = P[:, 2] * h1, P[:, 3] * h2; P[:, 2] -= a1; P[:, 3] += a1 - a2; P[:, 4] += a2
        P = P * np.where(cues[:, t, None] == np.arange(2), .9, .1)[:, None, :, None, None]; P /= P.sum((1, 2, 3, 4), keepdims=True)
        f = (P * pr).sum((1, 2, 3, 4)); go = (f >= th) | (last >= cool) | (t < S.WARM)
        ok = kept[:, t]; L = np.where(ok[:, None, None, None, None], pr, 1 - pr); P = np.where(go[:, None, None, None, None], P * L, P); P /= P.sum((1, 2, 3, 4), keepdims=True)
        last = np.where(go, 0, last + 1)
        if t >= S.WARM: gain += np.where(go, np.where(ok, 1., -1.), S.WITHHELD)
    v = float(((gain / S.STEPS + 1) / 2).mean()); base = st.fmean(S.play(w, S.make_policy("base"))[0] for w in W); g = st.fmean(S.play(w, S.make_policy("G"))[0] for w in W)
    return a, v - base, g - base
def do_filter(p):
    grid = [(th, c) for th in (.1, .15, .2, .25) for c in (25, 40, 60, 90)]
    X = p.map(filt, [(r, "tune", 300, th, c) for th, c in grid for r in R], 1); sc = {g: st.fmean(v for a, v, _ in X if a[3:] == g) for g in grid}
    best = max(sc, key=sc.get); print("filter chosen threshold, cooldown", best)
    X = p.map(filt, [(r, b, 60, *best) for r in R for b in range(24)], 1)
    report({"generator-aware filter": {r: [v for a, v, _ in X if a[0] == r] for r in R}, "G same blocks": {r: [g for a, _, g in X if a[0] == r] for r in R}})
if __name__ == "__main__":
    t = time.time()
    with Pool(3) as p: {"fresh": do_fresh, "cueworld": do_cue, "filter": do_filter}[MODE](p)
    print("wall", round(time.time() - t))
