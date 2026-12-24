"""Same extra development for the rule and for E: each gets a starting point averaged from 24 of its own ordinary fits on scratch seeds, and a narrower search.
Also scores all four long-search rules, so that nothing rests on picking the best one. usage: equal_L12.py STUDY_DIR PRETUNE_LOG"""
import sys, ast, statistics as st, time
from multiprocessing import Pool
sys.path.insert(0, sys.argv[1]); import L12 as M
R = list(M.WORLDS); LONG = [p for f, _, p in map(ast.literal_eval, [l for l in open(sys.argv[2]) if l.startswith("('simple'")])]
def ebuild(net): return lambda p: (lambda o: M.best(M.values(net, 4, p, o)))
def meta(i): s = f"rev-L12-meta-{i}"; return M.fit_rule(s), M.fit_outcomes(s, False, True)[1]
def job(a):
    i, rs, es = a; s = f"rev-L12-equal-{i}"; net, p0 = M.fit_outcomes(s, False, True); eb = ebuild(net); q = lambda w: [.4 * x for x in w]
    P = {"rule": M.learn("base", s)[0], "E": eb(p0), "rule, developed start": M.rule(M.tune(M.rule, rs, q(M.RULE_WIDTH), s, 0, M.BUDGET)),
         "E, developed start": eb(M.tune(eb, es, q(M.VALUE_WIDTH), s, M.BUDGET // 2, M.BUDGET // 2)), **{f"long-search rule {k}": M.rule(p) for k, p in enumerate(LONG)}}
    return {n: [sum(map(M.utility, M.test(p, M.WORLDS[r], f"{s}/{r}"))) / 200 for r in R] for n, p in P.items()}
if __name__ == "__main__":
    t = time.time()
    with Pool(4) as p:
        X = p.map(meta, range(24), 1); rs, es = ([st.fmean(c) for c in zip(*[x[k] for x in X])] for k in (0, 1)); print("rule start", [round(x, 3) for x in rs], "E start", [round(x, 3) for x in es])
        Z = p.map(job, [(i, rs, es) for i in range(48)], 1)
    def cmp(a, b):
        d = [[x - y for x, y in zip(z[a], z[b])] for z in Z]; m = [st.fmean(x) for x in d]; print(f"{a} minus {b}: {st.fmean(m):+.4f} (se {st.stdev(m)/len(m)**.5:.4f}) |", *(f"{st.fmean(c):+.3f}({st.stdev(c)/len(c)**.5:.3f})" for c in zip(*d)))
    for n in Z[0]: print(f"{n:24}", *(f"{st.fmean(z[n][j] for z in Z):.3f}" for j in range(3)))
    for a, b in [("E", "rule"), ("rule, developed start", "rule"), ("E, developed start", "E"), ("E", "rule, developed start"), ("E, developed start", "rule, developed start")] + [("E", f"long-search rule {k}") for k in range(4)]: cmp(a, b)
    print("wall", round(time.time() - t))
