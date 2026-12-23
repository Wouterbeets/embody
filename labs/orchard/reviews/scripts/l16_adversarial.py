"""L16 review tests on fresh bodies (integer seeds from 7,000,000; none used by the lab).
part 1: D against simpler rivals on the same bodies and practice budget.
part 2: clean-merge backfire on a larger sample, in a 2x2 of sensor noise and grip-lag, parents practised in that world.
Usage: l16_adversarial.py 1|2"""
from review_l13_l16_common import *
from multiprocessing import Pool
import L16 as m

R = ("compatible", "hidden dependency", "shifting environment")
real_body = m.draw_body


def factorial(regime, r):
    """'noise high/low, lag high/low': hidden-dependency and compatible ranges crossed; every other draw identical."""
    if regime in R:
        return real_body(regime, r)
    noise, lag = regime.split("/")
    couple = (0.015, 0.035) if lag == "lag+" else (0.0, 0.004)
    nz = (0.020, 0.040) if noise == "noise+" else (0.002, 0.008)
    b = {"couple": r.uniform(*couple), "tau": r.uniform(.03, .05), "delay": r.choice((1, 2)), "noise": r.uniform(*nz),
         "fast": r.uniform(.55, .75), "slow": r.uniform(.30, .42), "heavy": r.uniform(1.7, 2.6)}
    return b, m.CALM


m.draw_body = factorial


def test_merge(p, b):
    """Try both parents and the merge on 32 cases each, keep the best everywhere. No context."""
    v = [mean(b.both(g, 32)) for g in p]
    o = [*p, m.merge(p[0], p[1]) if v[0] >= v[1] else m.merge(p[1], p[0])]
    v.append(mean(b.both(o[2], 32)))
    return m.fixed(o[v.index(max(v))])


def firmer(share):
    def build(p, b):
        g = list(m.rank(p, b, 48)[0])
        g[5] = m.clamp(5, g[5] * share)
        return m.fixed(tuple(g))
    return build


def try_firmer(p, b):
    """No merge: both parents, and the better one with 40% more grip; keep the best of the three."""
    v = [mean(b.both(g, 32)) for g in p]
    g = list(p[0] if v[0] >= v[1] else p[1])
    g[5] = m.clamp(5, g[5] * 1.4)
    o = [*p, tuple(g)]
    v.append(mean(b.both(o[2], 32)))
    return m.fixed(o[v.index(max(v))])


def generalist(regime, seed, limit=4):
    s = m.streams(regime, seed, 0)
    body, _ = m.draw_body(regime, s["body"])
    cases = [m.draw_case(q % 2, body, None, 0., random.Random(f"{seed}/gen{q}")) for q in range(m.PARENT_CASES)]
    keep, m.PATCH_MAX = m.PATCH_MAX, limit
    g, _ = m.practise(m.ANCESTOR, cases, random.Random(f"{seed}/climb"), 2 * m.PARENT_ROUNDS)
    m.PATCH_MAX = keep
    return g


def one(job):
    regime, seed = job
    p, _, dev, test, _, _ = m.lineage(regime, seed, 0)
    ex = lambda pol: (lambda z: (mean(z[0]), z[1] / len(test), min(z[0][:2])))(m.exam(pol, test))
    out = {}
    for n, f in (("base", m.build_base), ("D", m.build_selector), ("A merge", m.build_union), ("test merge, no context", test_merge),
                 ("grip x1.4 rule", firmer(1.4)), ("grip x2 rule", firmer(2.)), ("test grip x1.4", try_firmer)):
        b = m.Bench(dev)
        pol = f(p, b)
        assert b.used == m.PRACTICE
        out[n] = ex(pol)
        if n == "D":                                   # same selector, features taken from another test case
            fs = [c.feats for c in test]
            random.Random(seed).shuffle(fs)
            it = iter(fs)
            out["D, shuffled readings"] = ex(lambda _: pol(next(it)))
    out["generalist, 4 settings"] = ex(m.fixed(generalist(regime, seed)))
    return out


def merges(job):
    cell, seed = job
    p, _ = m.raise_parents(cell, seed, 0)
    shared = len(m.patch(p[0]) & m.patch(p[1]))
    if shared > 1:
        return shared, 0., False
    s = m.streams(cell, seed, 0)
    body, shift = m.draw_body(cell, s["body"])
    dev = [m.draw_case(i % 2, body, None, 0., s["dev"]) for i in range(48)]
    r = random.Random(f"big-test/{seed}")              # twice the lab's test cases, to cut per-body noise
    test = [m.draw_case(k, body, shift, (i % 50 + 1) / 50, r) for i in range(100) for k in range(3)]
    a, b = m.rank(p, m.Bench(dev), 48)
    d = mean(m.exam(m.fixed(m.merge(a, b)), test)[0]) - mean(m.exam(m.fixed(a), test)[0])
    pair = any(x[4] < 25 and y[5] > 1 for x, y in (p, p[::-1]))
    return shared, d, pair


if __name__ == "__main__":
    with Pool(4) as pool:
        if sys.argv[1] == "1":
            n, base = 240, 7_000_000
            for g in R:
                z = pool.map(one, [(g, base + i) for i in range(n)], 4)
                print(f"{g}: {n} bodies, base {mean(x['base'][0] for x in z):.3f}, drops {100 * mean(x['base'][1] for x in z):.1f}%")
                for k in z[0]:
                    if k != "base":
                        print(f"   {k:24} {ci([x[k][0] - x['base'][0] for x in z])}  drops {100 * mean(x[k][1] - x['base'][1] for x in z):+.1f}pp  worst {mean(x[k][2] - x['base'][2] for x in z):+.3f}")
                for k in ("test merge, no context", "D, shuffled readings", "test grip x1.4", "generalist, 4 settings"):
                    print(f"   D minus {k:24} {ci([x['D'][0] - x[k][0] for x in z])}", flush=True)
        else:
            n, base = 700, 7_100_000
            for g in ("noise+/lag+", "noise+/lag-", "noise-/lag+", "noise-/lag-"):
                z = pool.map(merges, [(g, base + i) for i in range(n)], 8)
                for sh in (0, 1):
                    q = [x for x in z if x[0] == sh]
                    bad = [x[1] < -.01 for x in q]
                    print(f"{g} shared {sh}: n {len(q)} backfire {sum(bad)} ({mean(bad):.0%}) good {sum(x[1] > .01 for x in q)}  mean {ci([x[1] for x in q])}  worst {min(x[1] for x in q):+.3f}")
                    for pr in (True, False):
                        w = [x[1] for x in q if x[2] == pr]
                        if sh == 0 and w:
                            print(f"      {'one caps force, other grips' if pr else 'other clean pairs':28} n {len(w)} backfire {sum(x < -.01 for x in w)} mean {mean(w):+.3f}", flush=True)
