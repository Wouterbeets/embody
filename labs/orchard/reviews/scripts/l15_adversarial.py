"""L15 review tests on fresh review seeds, 12 blocks x 10 episodes per cell unless stated.
1 entangled bodies: part of each contact point belongs to the body (share v of its variance), so 'task' facts are not body-free.
  The rule threshold can move with the body too. Nothing in the record or the learner says so.
2 hidden hand error: each body's fingertip sits off the modelled one. Unmodelled, so it leaks into learned contacts by itself.
3 fair replay: donor trials learned with the donor's own body as separate unknowns, then only contacts and rules cross.
4 trust: F with other trust settings, against E as locked.
5 baseline: exploration bonus and a plain fixed-order explorer.
6 checks without content: E's schedule with a donor from an unrelated world, and extra solo trials equal to the checks.
"""
from review_l13_l16_common import *
from multiprocessing import Pool
import math
import L15 as L

M, O, X = "matching bodies", "different calibrations", "contradictory lessons"
BLOCKS = 12
real_worlds, real_tip = L.worlds, L.tip_and_jac


def entangled(v, rule):
    def worlds(g, seed, c):
        me, donor = real_worlds(g, seed, c)
        r = random.Random(f"entangle-{seed}")
        a, b = math.sqrt(1 - v), math.sqrt(v)
        shared = [k for k in range(L.SKILLS) if me._contacts[k] == donor._contacts[k]]
        for w in (me, donor):
            w._contacts = [[a * x + b * r.gauss(0, c["sd_contact"]) for x in q] if k in shared else q for k, q in enumerate(w._contacts)]
            if rule:
                w._rules = [(p, q, min(.8, max(.2, cut + r.gauss(0, rule)))) for p, q, cut in w._rules]
        return me, donor
    return worlds


class Hand(L.World):
    """Same world, but the real fingertip is not where the model puts it."""
    off = (0., 0., 0.)

    def _act(self, *a):
        keep, L.TIP = L.TIP, tuple(x + d for x, d in zip(L.TIP, self.off))
        try:
            return super()._act(*a)
        finally:
            L.TIP = keep


def hands(sd):
    def worlds(g, seed, c):
        out = real_worlds(g, seed, c)
        r = random.Random(f"hand-{seed}")
        for w in out:
            w.__class__ = Hand
            w.off = tuple(r.gauss(0, sd) for _ in range(3))
        return out
    return worlds


def fair_replay(me, offer):
    """Donor belief from its raw trials; import the exact marginal over contacts and the rule posterior."""
    d = L.Belief(me.c)
    for t in offer["trials"]:
        d.learn(t)
    for k in offer["contacts"]:
        for x in range(3):
            o = 7 + 3 * k + x
            prior = me.c["sd_contact"] ** 2
            post = d.P[o][o]
            var = 1 / max(1e-9, 1 / post - 1 / prior)      # strip the shared prior
            seen = d.m[o] * var / post
            me.absorb({o: 1.0}, seen - me.m[o], var)
        p = [a * b for a, b in zip(me.rule[k], d.rule[k])]
        me.rule[k] = [q / sum(p) for q in p]


real_practise = L.practise


def practise(opt, me, history, offer, world, cases, c):
    if opt.get("fair"):
        fair_replay(me, offer)
        opt = {}
    return real_practise(opt, me, history, offer, world, cases, c)


L.practise = practise
ARMS = dict(L.ARMS, R={"fair": 1})


def run(job):
    m, g, block, kw, hack = job
    L.worlds = {"none": lambda *a: real_worlds, "ent": entangled, "hand": hands}[hack[0]](*hack[1:])
    z = L.run_block(ARMS[m], g, f"review-{block}", dict(L.CFG, **kw))
    return z["score"], z["metrics"]["earlier_kept"], z["metrics"]["wrong_approach"]


def table(pool, title, cells):
    """cells: (label, regime, arms, settings for all, world hack, settings for arms only)"""
    print("\n" + title, flush=True)
    for label, g, arms, kw, hack, own in cells:
        js = [(m, g, i, dict(kw, **({} if m == "base" else own)), hack) for m in ("base", *arms) for i in range(BLOCKS)]
        z = pool.map(run, js, 1)
        b = z[:BLOCKS]
        print(f"  {label} | {g} | base {mean(x[0] for x in b):.3f} earlier {mean(x[1] for x in b):.3f}")
        for n, m in enumerate(arms, 1):
            a = z[n * BLOCKS:(n + 1) * BLOCKS]
            print(f"      {m} {ci([p[0] - q[0] for p, q in zip(a, b)])}  earlier {mean(p[1] - q[1] for p, q in zip(a, b)):+.3f}  wrong {mean(p[2] - q[2] for p, q in zip(a, b)):+.3f}", flush=True)


if __name__ == "__main__":
    N = ("none",)
    with Pool(4) as p:
        table(p, "0 as locked", [("locked", g, "BEFGHR", {}, N, {}) for g in (M, O, X)])
        table(p, "1 contacts partly owned by the body",
              [(f"body share {v} rule shift {r}", O, "BEFGR", {}, ("ent", v, r), {}) for v, r in ((.1, 0), (.25, 0), (.5, 0), (1, 0), (0, .15), (.25, .15), (.5, .15))])
        table(p, "2 hidden hand error", [(f"sd {s * 1000:.0f} mm", O, "BEFG", {}, ("hand", s), {}) for s in (.01, .02, .03)])
        table(p, "4 F trust (contact sd, rule weight)",
              [(f"{tc} {tr}", g, "FE", {}, N, {"trust_contact": tc, "trust_rule": tr}) for tc, tr in ((.02, .7), (.025, .6), (.025, .4), (.03, .5)) for g in (O, X)])
        print("\n5 baseline settings, base score by regime-free world")
        for b in (0., .1, .2, .4, .8):
            print("   bonus", b, round(mean(x[0] for x in p.map(run, [("base", M, i, {"contact_bonus": b}, N) for i in range(BLOCKS)], 1)), 3))
        table(p, "6 unrelated donor", [("no signal", M, "BEFG", {"scramble": True}, N, {})])
        print("\n6b solo budget: score", {n: round(mean(x[0] for x in p.map(run, [("base", M, i, {"budget": n}, N) for i in range(BLOCKS)], 1)), 3) for n in (8, 12, 16, 20, 24, 32, 46)})
