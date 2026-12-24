"""L06 G against the drop-old-observations rivals on fresh blocks. 'Drop 3' was picked on the factorial blocks, not on these.
Usage: python3 -I -B rival_L06.py KIT BLOCKS"""
import os, random, statistics as S, sys
sys.argv = [sys.argv[0], sys.argv[1], sys.argv[2]]
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import adv_L06 as A
from common import seed, show
from multiprocessing import Pool
if __name__ == "__main__":
    N = A.N
    with Pool(int(os.environ.get("N", 4))) as p: res = [x for y in p.map(A.job, [("random", g, seed("L06", "rival", g, i)) for g in A.R for i in range(N)], 1) for x in y]
    d = {}
    for a, g, s, *v in res: d.setdefault(a.split(" / ")[1], {}).setdefault(g, []).append(v)
    for x, y in (("G", "pooled"), ("drop 3", "pooled"), ("drop 6", "pooled"), ("G", "drop 3"), ("G", "drop 6")):
        q = {g: [a[0] - b[0] for a, b in zip(d[x][g], d[y][g])] for g in A.R}
        print(f"{x:6} - {y:6}", " | ".join(show(v) for v in q.values()), "| mean", show([z for v in q.values() for z in v]), "| calls", " ".join(show([a[2] - b[2] for a, b in zip(d[x][g], d[y][g])]) for g in A.R))
