"""Does a camera learned over many reaches erase F's gain? Is F safe when the other hand is near? Usage: python3 -I -B adv_L04.py KIT memory|near|power"""
import os, statistics as S, sys
from multiprocessing import Pool
K, MODE = sys.argv[1:3]
sys.path[:0] = [K, K + "/public", K + "/studies", os.path.dirname(os.path.abspath(__file__))]
import L04 as L
from common import seed, show
R = list(L.REGIMES)

def cross(a, b): return (a[1]*b[2]-a[2]*b[1], a[2]*b[0]-a[0]*b[2], a[0]*b[1]-a[1]*b[0])
def solve(A, b):
    n = len(b); M = [row[:] + [y] for row, y in zip(A, b)]
    for i in range(n):
        p = max(range(i, n), key=lambda r: abs(M[r][i])); M[i], M[p] = M[p], M[i]
        for r in range(n):
            if r != i:
                f = M[r][i] / M[i][i]; M[r] = [x - f * y for x, y in zip(M[r], M[i])]
    return [M[i][n] / M[i][i] for i in range(n)]

class Memory:
    """Ridge fit of one camera error (small turn, shift, depth scale) from past reaches. One mean sighting per reach. No truth used."""
    SD = [0.021] * 3 + [0.004] * 3 + [0.01]; NOISE = 0.008
    def __init__(self): self.reaches, self.fit = [], [0.0] * 7
    @staticmethod
    def rows(r):   # seen-minus-felt = turn x r + shift + scale * r
        c = [cross(e, r) for e in ((1, 0, 0), (0, 1, 0), (0, 0, 1))]
        return [[c[0][i], c[1][i], c[2][i], *[float(i == j) for j in range(3)], r[i]] for i in range(3)]
    def error(self, x):
        return tuple(sum(a * b for a, b in zip(row, self.fit)) for row in self.rows(L.sub(x, L.CAM)))
    def add(self, r, e):
        self.reaches.append((r, e))
        A = [[(1 / self.SD[i] ** 2 if i == j else 0.0) for j in range(7)] for i in range(7)]; b = [0.0] * 7
        for r, e in self.reaches:
            for row, y in zip(self.rows(r), e):
                for i in range(7):
                    b[i] += row[i] * y / self.NOISE ** 2
                    for j in range(7): A[i][j] += row[i] * row[j] / self.NOISE ** 2
        self.fit = solve(A, b)

class Cal(L.Base):
    """Baseline (joints for the hand) with the target corrected by the camera error learned on PAST reaches only."""
    def __init__(self, side, mem, gap):
        super().__init__(side, L.KNOBS["base"]); self.mem, self.gap = mem, gap
        self.off, self.n, self.rs, self.es = L.ORIGIN, 0, [], []
    def see_target(self, f):   # same gate and filter as base, on the raw picture; corrected at use
        super().see_target(f)
    def see_hand(self, f):
        p = f["palms"].get(self.side)
        if not p: return
        fkp = L.palm_of(f["q"], self.side); pred = L.add(fkp, self.mem.error(fkp))
        if L.jump(p, L.add(pred, self.off)) > 24: return      # F's gate
        e = L.sub(L.lift(*p[:3]), fkp); self.rs.append(L.sub(fkp, L.CAM)); self.es.append(e); self.n += 1
        if self.gap: self.off = L.add(self.off, L.sub(L.sub(L.lift(*p[:3]), pred), self.off), 1 / self.n)
    def step(self, obs):
        g = super().step(obs)
        if self.target is None: return g
        t = L.sub(self.target, self.mem.error(self.target))
        return L.sub(L.sub(t, self.off), self.tip(obs["q"]))
    def close(self):
        if self.es: self.mem.add(*(tuple(S.fmean(v[i] for v in x) for i in range(3)) for x in (self.rs, self.es)))

def worlds(g, s, keep):
    ws = [L.make_world(L.REGIMES[g], s, i) for i in range(L.EPISODES)]
    first = {}
    for w in ws:
        if keep in ("camera", "camera+body"):
            for k in ("cam", "axes", "depth_scale"): w[k] = ws[0][k]
        if keep == "camera+body":
            f = first.setdefault(w["side"], w)
            for k in ("bias", "tip"): w[k] = f[k]
    return ws

def job(a):
    keep, g, s = a; out = {}
    if keep.startswith("near"):
        cm = float(keep.split()[1]) / 100
        ws = worlds(g, s, "fresh")
        r = L.random.Random(s)
        for w in ws:
            v = L.ball(r, cm * .75, cm * 1.25); w["other_palm"] = L.add(L.palm_of(L.reach(w["side"], w["path"][0])[0], w["side"]), v)
        arms = ("base", "C", "F")
    else: ws, arms = worlds(g, s, keep), ("base", "F") if MODE == "power" else ("base", "F", "cal", "cal+F")
    for m in arms:
        mem, rs = Memory(), []
        for w in ws:
            p = Cal(w["side"], mem, m == "cal+F") if m.startswith("cal") else L.make_policy(m, w["side"])
            rs.append(L.roll(w, p))
            if m.startswith("cal"): p.close()
        q = L.summarize(rs)["metrics"]
        sc = [1 - min(1, x["error"] / L.SCALE) for x in rs]
        out[m] = dict(score=S.fmean(sc), early=S.fmean(sc[:4]), mid=S.fmean(sc[4:12]), late=S.fmean(sc[12:]), lost=q["lost"] / 24,
                      inv=q["inverted"], moves=q["moves"], still=q["still"] / 24, swap=q["swap_error_mm"] * q["swap_episodes"], nsw=q["swap_episodes"])
    return keep, g, out

if __name__ == "__main__":
    keeps, n = {"memory": (["camera", "camera+body", "fresh"], 24), "near": (["near 6", "near 10", "near 15"], 16), "power": (["fresh"], 120)}[MODE]
    with Pool(int(os.environ.get("N", 4))) as p: res = p.map(job, [(k, g, seed("L04", MODE, g, i)) for k in keeps for g in R for i in range(n)], 1)
    for k in keeps:
        d = {g: [o for kk, gg, o in res if (kk, gg) == (k, g)] for g in R}; arms = list(d[R[0]][0])
        print("\n==", k, "| regimes:", R)
        for m in arms: print(f"{m:7}", " ".join(f"{S.fmean(o[m]['score'] for o in d[g]):.3f}" for g in R), "| reaches 1-4, 5-12, 13-24:", " / ".join(",".join(f"{S.fmean(o[m][z] for o in d[g]):.3f}" for z in ("early", "mid", "late")) for g in R))
        pairs = [("F", "base")] + ([("cal", "base"), ("F", "cal"), ("cal+F", "cal"), ("cal+F", "F")] if "cal" in arms else [("C", "base")])
        for a, b in pairs:
            if a in arms: print(f"{a+' - '+b:14}", " | ".join(show([o[a]["score"] - o[b]["score"] for o in d[g]]) for g in R), "| mean", f"{S.fmean(o[a]['score']-o[b]['score'] for g in R for o in d[g]):+.3f}")
        def guards(sel):
            t = lambda m, c: sum(o[m][c] for o in sel)
            return (S.fmean(o["F"]["lost"] - o["base"]["lost"] for o in sel), t("F", "inv") / t("F", "moves") - t("base", "inv") / t("base", "moves"),
                    S.fmean(o["F"]["still"] - o["base"]["still"] for o in sel), t("F", "swap") / t("F", "nsw") - t("base", "swap") / t("base", "nsw"))
        for g in R: print("  F guards (lost, inverted, still, swap mm)", g, " ".join(f"{x:+.4f}" for x in guards(d[g])))
        if MODE == "power":
            import random; r = random.Random(1); N = 3000; ok = 0; fails = {}
            for _ in range(N):
                bad, m = set(), []
                for g in R:
                    sel = r.choices(d[g], k=12); m.append(S.fmean(o["F"]["score"] - o["base"]["score"] for o in sel)); z = guards(sel)
                    if m[-1] < -.02: bad.add("regime " + g)
                    for v, lim, nm in zip(z, (.02, .02, .01, 2.0), ("lost", "inverted", "still", "swap")):
                        if v > lim: bad.add(f"{nm} {g}")
                if S.fmean(m) < .03: bad.add("mean")
                ok += not bad
                for b in bad: fails[b] = fails.get(b, 0) + 1
            print("P(pass 12-block confirmation) =", ok / N, {k: round(v / N, 3) for k, v in sorted(fails.items(), key=lambda t: -t[1])})
