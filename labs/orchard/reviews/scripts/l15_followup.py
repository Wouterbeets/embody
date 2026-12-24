"""L15 follow-up on a second set of fresh seeds (24 blocks), chosen before looking at them.
a: E as locked against F with contact trust 0.03 and rule weight 0.5 (picked on the first review seeds).
b: how likely is E to break its wrong-approach guard (+0.03) in a 12-block confirmation?"""
from l15_adversarial import *


def one(job):
    m, g, i, kw = job
    L.worlds = real_worlds
    z = L.run_block(ARMS[m], g, f"review2-{i}", dict(L.CFG, **kw))
    return z["score"], z["metrics"]["wrong_approach"], z["metrics"]["earlier_kept"]


if __name__ == "__main__":
    n, soft = 24, {"trust_contact": .03, "trust_rule": .5}
    cells = [(m, g, kw) for g in (M, O, X) for m, kw in (("base", {}), ("E", {}), ("F", {}), ("F", soft))]
    with Pool(int(sys.argv[1]) if sys.argv[1:] else 4) as p:
        z = p.map(one, [(m, g, i, kw) for m, g, kw in cells for i in range(n)], 1)
    z = [z[k * n:(k + 1) * n] for k in range(len(cells))]
    d = lambda a, b, k: [x[k] - y[k] for x, y in zip(a, b)]
    for r, g in enumerate((M, O, X)):
        b, e, f, s = z[4 * r:4 * r + 4]
        print(g, "\n  E-base", ci(d(e, b, 0)), "\n  F retuned-base", ci(d(s, b, 0)), "\n  E-F locked", ci(d(e, f, 0)), "\n  E-F retuned", ci(d(e, s, 0)))
        w = d(e, b, 1)
        q = random.Random(3)
        over = mean(mean(q.choices(w, k=12)) > .03 for _ in range(20000))
        print("  E wrong approach-base", ci(w), " chance a 12-block mean exceeds +0.03:", round(over, 3))
