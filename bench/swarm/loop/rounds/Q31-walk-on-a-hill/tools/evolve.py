"""Evolution strategy (CMA-ES) on whole trials of version 5: evolve.py OUT.json START.json|grown [--pop N --per N --sigma S --gens N ...]

Every number in think.h moves except those whose step is zero or that are named in --hold. Every generation draws new trials and plays all
its bodies on the same ones. A checkpoint is written each generation; the same command continues from it. Search trials are short:
18 s, faults early, at most 3 falls, physics mode 7, delays drawn as the track draws them.
"""
import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

import fast

MIX = fast.FAMILIES


def value(r, a):
    """What the search climbs: the score, with a cap of its own on progress (a short trial spends more of its time starting), less a price per fall, and less a price for feet that slide,
    effort and quick steps beyond the limits. The guards are means over trials, so the limits are held against means."""
    v = (np.minimum(a.cap, r[..., fast.UPTIME] * (r[..., fast.PROGRESS] - r[..., fast.SKATED]) / (3.5 * a.seconds)) - a.price * r[..., fast.FALLS]).mean(-1)
    for column, limit, price in ((fast.SLIDE, a.slide, 3.), (fast.EFFORT, a.effort, 4.), (fast.STEPS, a.steps, .2)):
        v = v - price * np.maximum(0, r[..., column].mean(-1) - limit)
    return v


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out"), p.add_argument("start"), p.add_argument("--hold", default="")
    p.add_argument("--pop", type=int, default=36), p.add_argument("--per", type=int, default=16), p.add_argument("--sigma", type=float, default=.5)
    p.add_argument("--gens", type=int, default=100), p.add_argument("--mode", type=int, default=7), p.add_argument("--seconds", type=float, default=18)
    p.add_argument("--price", type=float, default=.04), p.add_argument("--seed0", type=int, default=310000), p.add_argument("--maxfalls", type=int, default=3)
    p.add_argument("--slide", type=float, default=.31), p.add_argument("--effort", type=float, default=.175), p.add_argument("--steps", type=float, default=5.2)
    p.add_argument("--cap", type=float, default=9)
    p.add_argument("--plain", action="store_true", help="level ground and no trouble, to find a gait first")
    a = p.parse_args()
    ids = np.array([i for i in range(fast.NP) if fast.STEP[i] > 0 and fast.NAMES[i] not in a.hold.split(",")])
    scale, n = fast.STEP[ids], len(ids)
    out = Path(a.out)
    full = fast.P0.copy()
    if a.start == "grown":
        full[fast.NAMES.index("AGE")], full[fast.NAMES.index("TAU")] = 2.5, 5.          # the middle of what the track draws
    else:
        full = fast.load(a.start)
    m, sigma, C, pc, ps, gen, history = full[ids] / scale, a.sigma, np.eye(n), np.zeros(n), np.zeros(n), 0, []
    if out.exists():
        d = json.load(open(out))
        full, m, sigma, C, pc, ps, gen, history = (np.array(d["p"]), np.array(d["m"]), d["sigma"], np.array(d["C"]), np.array(d["pc"]), np.array(d["ps"]), d["gen"], d["history"])
    mu = a.pop // 2
    w = np.log(a.pop / 2 + .5) - np.log(np.arange(1, mu + 1))
    w /= w.sum()
    eff = 1 / (w ** 2).sum()
    cs, cc = (eff + 2) / (n + eff + 5), (4 + eff / n) / (n + 4 + 2 * eff / n)
    c1 = 2 / ((n + 1.3) ** 2 + eff)
    cm = min(1 - c1, 2 * (eff - 2 + 1 / eff) / ((n + 2) ** 2 + eff))
    damp, chi = 1 + cs + 2 * max(0, np.sqrt((eff - 1) / (n + 1)) - 1), np.sqrt(n) * (1 - 1 / (4 * n) + 1 / (21 * n * n))
    kw = dict(mode=a.mode, seconds=a.seconds, maxfalls=a.maxfalls, **(dict(relief=False, events=()) if a.plain else {}))
    check = [(f, 600000 + 100 * fast.FAMILIES.index(f) + i) for f in fast.FAMILIES for i in range(12)]
    half = a.pop // 2
    while gen < a.gens:
        start = time.time()
        rng = np.random.default_rng([a.seed0, gen])
        lam, B = np.linalg.eigh((C + C.T) / 2)
        root = np.sqrt(np.maximum(lam, 1e-12))
        z = rng.standard_normal((half, n))
        y = np.concatenate([z, -z]) * root @ B.T                 # mirrored pairs
        P = np.tile(full, (2 * half, 1))
        P[:, ids] = (m + sigma * y) * scale
        trials = [(MIX[i % len(MIX)], a.seed0 + gen * a.per + i) for i in range(a.per)]
        r = fast.run(P, trials, **kw)
        v = value(r, a)
        order = np.argsort(-v)[:mu]
        dy = w @ y[order]
        m = m + sigma * dy
        ps = (1 - cs) * ps + np.sqrt(cs * (2 - cs) * eff) * (B @ ((dy @ B) / root))
        h = np.linalg.norm(ps) / np.sqrt(1 - (1 - cs) ** (2 * (gen + 1))) < (1.4 + 2 / (n + 1)) * chi
        pc = (1 - cc) * pc + h * np.sqrt(cc * (2 - cc) * eff) * dy
        C = (1 - c1 - cm) * C + c1 * (np.outer(pc, pc) + (1 - h) * cc * (2 - cc) * C) + cm * (y[order].T * w) @ y[order]
        sigma *= np.exp(min(1, cs / damp * (np.linalg.norm(ps) / chi - 1)))
        gen += 1
        full[ids] = m * scale
        line = dict(gen=gen, mean=round(float(v.mean()), 4), best=round(float(v.max()), 4), falls=round(float(r[..., fast.FALLS].mean()), 2), slide=round(float(r[..., fast.SLIDE].mean()), 3),
                    effort=round(float(r[..., fast.EFFORT].mean()), 3), steps=round(float(r[..., fast.STEPS].mean()), 2), sigma=round(float(sigma), 4))
        if gen % 10 == 0 or gen == a.gens:
            c = fast.run(full, check, **kw)[0]
            line["check"], line["table"] = round(float(value(c, a)), 4), fast.table(c, check, not a.plain)
        history.append(line)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(names=fast.NAMES, p=full.tolist(), m=m.tolist(), sigma=float(sigma), C=C.tolist(), pc=pc.tolist(), ps=ps.tolist(), gen=gen, history=history, args=vars(a))))
        os.replace(tmp, out)
        print(json.dumps(line), f"{time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
