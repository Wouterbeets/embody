"""Checks outside the 8 catalogue arms, on scratch seeds only: score bounds, a no-signal placebo, nuisances.
python3 -I -B tests/aux_L07.py out/L07/checks.json"""
import heapq
import json
import random
import sys
from multiprocessing import Pool
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / "public"), str(ROOT / "studies")]
import L07

SEEDS = range(50000, 50040)
NUISANCE = {
    "nominal": {}, "fails rarer x0.5": {"fail_scale": 0.5}, "fails likelier x1.5": {"fail_scale": 1.5},
    "location noise 0.03 m": {"noise": 0.03}, "location noise 0.30 m": {"noise": 0.30},
    "a save costs 0.5": {"save_cost": 0.5}, "a failure costs 20": {"fail_cost": 20.0},
}


def clairvoyant(worlds):
    """Strict upper bound for any policy: cheapest route when every draw is known in advance.
    A failed attempt costs at least fail_cost, so a later attempt can only help by its own route."""
    total = n = 0
    for w in worlds:
        for trip, (s, g) in enumerate(w.trips):
            ideal, best = L07.plan(w.nav, g, L07.NOPEN)[s], L07.INF
            for k in range(L07.ATTEMPTS):
                dist, heap = {s: 0.0}, [(0.0, s)]
                while heap:
                    d, a = heapq.heappop(heap)
                    if a == g or d > dist[a]:
                        if a == g:
                            best = min(best, d + k * w.phys["fail_cost"])
                            break
                        continue
                    for b, _ in w.nav[a]:
                        for mode in (0, 1):
                            hit = w.step(trip, k, a, b, mode)
                            if hit and hit[0]:
                                continue
                            v = d + L07.PACE[mode] + (w.phys["save_cost"] if hit else 0)
                            if v < dist.get(b, L07.INF):
                                dist[b] = v
                                heapq.heappush(heap, (v, b))
            total, n = total + (ideal / best if best < L07.INF else 0), n + 1
    return total / n


class Informed(L07.Policy):
    """Knows every object and when it goes, not the luck. A practical ceiling, not a strict one."""
    world = None

    def penalties(self):
        w, ph = self.world, self.world.phys
        pen = [[0.0] * L07.N for _ in range(4)]
        for b in range(L07.N):
            for a, axis in self.nav[b]:
                for mode in (0, 1):
                    p, share, _ = w.risk(self.now, a, b, mode)
                    cost = p * ((1 - share) * ph["save_cost"] + share * (ph["fail_cost"] + 4))
                    pen[2 * axis + mode][b] = max(pen[2 * axis + mode][b], cost)
        return pen


def informed(world):
    def make(nav):
        p = Informed(nav)
        p.world = world
        return p
    return L07.run([world], make)["score"]


def placebo(cls):
    """Same arm, same number of saves, but each save is filed under a random cell."""
    class Shuffled(cls):
        def saved(self, cell, point, axis, mode):
            self.rng = getattr(self, "rng", None) or random.Random(7)
            c = self.rng.choice([c for c in range(L07.N) if self.nav[c]])
            super().saved(c, L07.xy(c), axis, mode)
    return Shuffled


class RandomTies(L07.Policy):
    """Baseline that picks among equal routes at random each trip instead of always the same one."""
    def setup(self): self.rng = random.Random(11)
    def new_trip(self, trip):
        super().new_trip(trip)
        self.jitter = [self.rng.uniform(0, 0.01) for _ in range(L07.N)]
    def extra(self, pen):
        for c, w in enumerate(self.jitter): L07.add(pen, c, w)


def job(args):
    nuisance, regime, seed = args
    ws, out = L07.build(regime, seed, NUISANCE[nuisance]), {}
    for m, (cls, k) in L07.ARMS.items():
        x = L07.run(ws, lambda nav: cls(nav, **k))
        out[m] = x["score"]
        if nuisance == "nominal":
            for g in L07.KEYS[1:]:
                out[f"guard {m} {g}"] = x["metrics"][g] / x["metrics"]["trips"]
        if nuisance == "nominal" and m != "base":
            out["placebo " + m] = L07.run(ws, lambda nav: placebo(cls)(nav, **k))["score"]
    if nuisance == "nominal":
        out["base random ties"] = L07.run(ws, RandomTies)["score"]
        out["C tie-break only"] = L07.run(ws, lambda nav: L07.SoftRisk(nav, w=0.01, sigma=0.2))["score"]
        out["clairvoyant"] = clairvoyant(ws)
        out["informed"] = sum(map(informed, ws)) / len(ws)
    return out


if __name__ == "__main__":
    jobs = [(n, r, s) for n in NUISANCE for r in L07.REGIMES for s in (SEEDS if n == "nominal" else SEEDS[:16])]
    with Pool(4) as pool:
        rows = pool.map(job, jobs, 1)
    table = {}
    for (n, r, _), row in zip(jobs, rows):
        for k, v in row.items():
            table.setdefault(n, {}).setdefault(k, {}).setdefault(r, []).append(v)
    table = {n: {k: {r: round(sum(v) / len(v), 5) for r, v in d.items()} for k, d in t.items()}
             for n, t in table.items()}
    Path(sys.argv[1]).write_text(json.dumps(table, indent=1) + "\n")
    for n, t in table.items():
        print(n)
        for k, d in t.items():
            own = [v if k in ("base", "clairvoyant", "informed") or k[:5] == "guard" else v - t["base"][r] for r, v in d.items()]
            print(f"  {k:24}", *(f"{v:+.4f}" for v in own), f"mean {sum(own)/3:+.4f}")
