"""L13 review tests on fresh review seeds, 12 blocks x 60 episodes per cell.
1 headroom: can ANY practice order beat uniform? A clairvoyant chooser that sees the learner and the truth.
2 isolated practice: a trial runs only the chosen skill (prerequisites set up for you); the test still runs the whole chain.
3 skill-balanced arms: B, C, D, F draw over (skill, context) pairs, base draws over skills first. Give them base's balance.
4 fair replay: equal cost and no distractors, larger sample than the lab's.
"""
from review_l13_l16_common import *
from multiprocessing import Pool
import L13

EASY, COST, NEW = L13.REGIMES
BLOCKS, EPS = 12, 60


class Alone(L13.World):
    def __init__(self, *a):
        super().__init__(*a)
        self.full, self.chain = self.chain, {i: (i,) for i in self.chain}


def test_score(w, l):
    keep, w.chain = w.chain, getattr(w, "full", w.chain)
    out = mean(L13.competence(w, l).values())
    w.chain = keep
    return out


def clairvoyant(w, box, per_cost, home):
    """Task with most expected first-try exposure of steps the learner still gets wrong, weighted by test use."""
    use = {}
    for i, c in w.test:
        for j in getattr(w, "full", w.chain)[i]:
            use[j, c] = use.get((j, c), 0) + 1

    def choose(rec, tag):
        l, ok = box[0], {}
        best = None
        for i, c in w.menu:
            if i in w.noise:
                continue
            alive = gain = steps = fall = 0.0
            alive = 1.0
            for k, j in enumerate(w.chain[i], 1):
                if (j, c) not in ok:
                    g, a = l.rows(j, w.family[j], c)
                    def p(rows, right):
                        import math
                        e = [math.exp(sum(v) / L13.TEMP) for v in zip(*rows)]
                        return e[right] / sum(e)
                    ok[j, c] = p(g, w.grip[j]) * p(a, w.aim[j][c]) * (1 - w.slip[j])
                q = ok[j, c]
                gain += alive * (1 - q) * use.get((j, c), 1)
                steps += alive
                fall += alive * (1 - q) * k
                alive *= q
            v = gain / (steps + alive + home * fall) if per_cost else gain
            if best is None or v > best[0]:
                best = v, (i, c)
        return best[1]
    return choose


def run(job):
    kind, method, g, block, opt = job
    L13.DISTRACTORS = opt.get("distractors", 2)
    budget = opt.get("budget", L13.REGIMES[g])
    out = []
    for n in range(EPS):
        s = f"review-{g}-{block}/{n}"
        w = (Alone if opt.get("alone") else L13.World)(s, budget[3], n % 2 == 1)
        if method == "oracle":
            box, real = [None], L13.Learner
            def make(share, box=box, real=real):
                box[0] = real(share)
                return box[0]
            L13.Learner = make
            l, _, _ = L13.practise(w, clairvoyant(w, box, budget[1] < 1e6, budget[2]), budget, s)
            L13.Learner = real
        else:
            choose = L13.make_policy(method, s, opt.get("knob"))
            if opt.get("balanced"):
                rng, inner = random.Random("bal" + s), choose
                size = {i: sum(x[0] == i for x in w.menu) for i, _ in w.menu}
                def choose(rec, tag):         # thinning: accept in proportion to 1/contexts on the menu
                    while True:
                        x = inner(rec, tag)
                        if rng.random() < min(size.values()) / size[x[0]]:
                            return x
            l, _, _ = L13.practise(w, choose, budget, s)
        out.append(test_score(w, l))
    return mean(out)


def table(pool, title, rows, regimes):
    """rows: (label, method, options for both, options for the arm only)"""
    print("\n" + title, flush=True)
    for label, m, both, own in rows:
        line = f"  {label:26}"
        for g in regimes:
            b = dict(both)
            if "budget" in b:
                b["budget"] = (*b["budget"], L13.REGIMES[g][3])
            js = [("x", k, g, i, dict(b, **(own if k == m else {}))) for k in ("base", m) for i in range(BLOCKS)]
            z = pool.map(run, js, 1)
            line += f" | {mean(z[:BLOCKS]):.3f} {ci([p - q for p, q in zip(z[BLOCKS:], z[:BLOCKS])])}"
        print(line, flush=True)


if __name__ == "__main__":
    R = (EASY, COST, NEW)
    print("columns:", *R, " cell: base score, arm-base [95% block bootstrap] blocks won")
    with Pool(4) as p:
        table(p, "1 clairvoyant chooser", [("clairvoyant", "oracle", {}, {})], R)
        al = {"alone": 1}
        table(p, "2 skills practised alone, tested in chains",
              [(f"{m} locked", m, al, {}) for m in "ABCDEFGH"]
              + [(f"B width {k}", "B", al, {"knob": k}) for k in (.1, .2, .8)]
              + [(f"H rehearsal {k}", "H", al, {"knob": k}) for k in (.1, .5)]
              + [("clairvoyant", "oracle", al, {})], R)
        table(p, "2b as 2, no distractors", [(f"{m} locked", m, dict(al, distractors=0), {}) for m in "ABDGH"]
              + [("B width 0.2", "B", dict(al, distractors=0), {"knob": .2})], R)
        table(p, "3 same skill balance as base", [(m, m, {}, {"balanced": 1}) for m in "BCDF"], (NEW,))
        fair = {"distractors": 0, "budget": (100000, 200., .25)}
        table(p, "4 equal cost 200, no distractors", [("G", "G", fair, {}), ("A", "A", fair, {})], (EASY, NEW))
        table(p, "4b costly recovery, no distractors", [("G", "G", {"distractors": 0}, {}), ("A", "A", {"distractors": 0}, {})], (COST,))
        table(p, "4c locked setting, fresh seeds", [("G", "G", {}, {}), ("A", "A", {}, {})], R)
