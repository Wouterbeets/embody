"""L04 F, hand occlusion: is the rise in moves away from the target really above the 0.02 limit? Usage: python3 -I -B guard_L04.py KIT BLOCKS
Rule fixed before running: no freeze only if the 95% interval lies wholly above 0.02."""
import os, random, sys
from multiprocessing import Pool
K, N = sys.argv[1], int(sys.argv[2]); sys.path[:0] = [K, K + "/public", K + "/studies", os.path.dirname(os.path.abspath(__file__))]
import L04 as L
from common import seed
def job(i):
    s = seed("L04", "guard", "hand occlusion", i); a, b = (L.evaluate(m, "hand occlusion", s)["metrics"] for m in ("base", "F"))
    return a["inverted"], a["moves"], b["inverted"], b["moves"]
def rise(x): a, b, c, d = map(sum, zip(*x)); return c / d - a / b
if __name__ == "__main__":
    with Pool(int(os.environ.get("N", 4))) as p: d = p.map(job, range(N), 4)
    r = random.Random(1); b = sorted(rise(r.choices(d, k=N)) for _ in range(2000)); t = [rise(r.choices(d, k=12)) <= .02 for _ in range(4000)]
    print(f"{N} blocks: rise {rise(d):+.4f} [{b[50]:+.4f},{b[1949]:+.4f}], limit +0.0200; a 12-block draw meets the limit {sum(t)/4000:.0%}")
