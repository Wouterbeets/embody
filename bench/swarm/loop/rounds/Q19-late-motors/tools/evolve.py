"""Evolution strategy (CMA-ES) on whole trials: evolve.py OUT.json START.json|champion GROUPS [--pop N --per N --sigma S --gens N ...]

GROUPS: letters from b (gait and steering numbers), m (lean, foot yaw, torque tables), s (changes of the gait while turning),
l (changes of the gait with the measured delay), p (the predictor), e (ticks before the first turn). --measure lets the predictor use the measured delay.
Every generation draws new trials and plays all its bodies on the same ones. A checkpoint is written each generation; the same
command continues from it. Search trials are short: 18 s, faults early, at most 3 falls, physics mode 1.
"""
import argparse
import json
import os
import time
from pathlib import Path

import numpy as np

import fast
from names import BASE, LATER, MEASURE, MORE, PREDICT, PREDICT0, SLOPES

MIX = ("weak_knee", "shove", "payload", "ice", "ice", "shove", "payload", "imu_bias")       # before ice was slippery the second one was a weak knee


def steps(ids):
    """Size of a first step per number, as a share of its present size, with a floor."""
    out = []
    for i in ids:
        if i in SLOPES:
            out.append(max(abs(fast.P0[i - 89]), .08))
        elif i in LATER:
            out.append(max(abs(fast.P0[i - 137]), .08) if i < 185 else .3)
        elif i in PREDICT:
            out.append(3 * PREDICT0[i - 186])           # hand-made physics: rough, so it may move further
        elif i >= 59:
            out.append(.8)              # torque tables, share of full torque
        elif i >= 55:
            out.append(1.)              # rad, or share of full torque, at full turn
        else:
            out.append(max(abs(fast.P0[i]), .08))
    return np.array(out)


def value(r, a):
    """What the search climbs: the score without its cap on progress, less a price per fall, and less a price for feet that slide,
    effort and quick steps beyond the limits. The guards are means over trials, so the limits are held against means."""
    v = (r[..., fast.UPTIME] * (r[..., fast.PROGRESS] - r[..., fast.SKATED]) / (2 * a.seconds) - a.price * r[..., fast.FALLS]).mean(-1)
    for column, limit, price in ((fast.SLIDE, a.slide, 3.), (fast.EFFORT, a.effort, 4.), (fast.STEPS, a.steps, .2)):
        v = v - price * np.maximum(0, r[..., column].mean(-1) - limit)
    return v


def main():
    p = argparse.ArgumentParser()
    p.add_argument("out"), p.add_argument("start"), p.add_argument("groups")
    p.add_argument("--pop", type=int, default=36), p.add_argument("--per", type=int, default=8), p.add_argument("--sigma", type=float, default=.05)
    p.add_argument("--gens", type=int, default=100), p.add_argument("--mode", type=int, default=1), p.add_argument("--seconds", type=float, default=18)
    p.add_argument("--price", type=float, default=.03), p.add_argument("--seed0", type=int, default=220000), p.add_argument("--maxfalls", type=int, default=3)
    p.add_argument("--slide", type=float, default=.45), p.add_argument("--effort", type=float, default=.175), p.add_argument("--steps", type=float, default=5.2)
    p.add_argument("--ramp", type=int, default=20, help="generations until the delays have their full size; they start at 30%%")
    p.add_argument("--check", type=int, default=16, help="trials per family, every tenth generation")
    p.add_argument("--measure", action="store_true")
    a = p.parse_args()
    ids = np.array(BASE * ("b" in a.groups) + [52] * ("e" in a.groups) + MORE * ("m" in a.groups) + SLOPES * ("s" in a.groups) + LATER * ("l" in a.groups) + PREDICT * ("p" in a.groups))
    scale, n = steps(ids), len(ids)
    out = Path(a.out)
    full = fast.P0.copy() if a.start == "champion" else np.array(json.load(open(a.start))["p"])
    full = np.concatenate([full, np.zeros(fast.NP - len(full))])
    if "p" in a.groups and not full[PREDICT].any():
        full[PREDICT] = PREDICT0
    full[MEASURE] = a.measure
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
    kw = dict(mode=a.mode, seconds=a.seconds, maxfalls=a.maxfalls)
    check = [(f, 600000 + i) for f in fast.FAMILIES[:5] for i in range(a.check)]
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
        size = min(1, .3 + .7 * gen / max(1, a.ramp))
        delays = [(m_ * size, round(k * size)) for m_, k in (fast.late.draw(*t) for t in trials)]
        r = fast.run(P, trials, delays=delays, **kw)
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
            line["check"], line["table"] = round(float(value(c, a)), 4), fast.table(c, check)
        history.append(line)
        tmp = out.with_suffix(".tmp")
        tmp.write_text(json.dumps(dict(p=full.tolist(), m=m.tolist(), sigma=float(sigma), C=C.tolist(), pc=pc.tolist(), ps=ps.tolist(), gen=gen, history=history, args=vars(a))))
        os.replace(tmp, out)
        print(json.dumps(line), f"{time.time() - start:.0f}s", flush=True)


if __name__ == "__main__":
    main()
