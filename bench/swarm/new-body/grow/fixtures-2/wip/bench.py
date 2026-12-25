"""One skill from its stance, in saved kitchens.  bench.py cabinet 1 2 5 [--pic]"""
import sys, time, math, numpy as np
from scene import Scene
import mujoco, overhead, arms
TMAX = 20000; CLEAR = 0.21; NEAR = 0.45; OFF = 0.0; ONLY = -1; ERR = 0.0; SEED = 0
np.set_printoptions(precision=3, suppress=True, linewidth=180)

def door_info(s):
    """Truth for the stand-in eye: middle of each handle bar, and which way the fixture faces."""
    m, d, out = s.m, s.d, []
    for j in s.doors:
        b, P = m.jnt_bodyid[j], []
        for g in range(m.ngeom):
            x = m.geom_bodyid[g]
            while x and x != b: x = m.body_parentid[x]
            if x and m.geom_contype[g] and ("handle" in m.geom(g).name):
                c = np.array(np.meshgrid(*[[-1, 1]] * 3)).reshape(3, -1).T * m.geom_aabb[g][3:] + m.geom_aabb[g][:3]
                P.append(d.geom_xpos[g] + c @ d.geom_xmat[g].reshape(3, 3).T)
        P = np.concatenate(P); h = 0.5 * (P.min(0) + P.max(0))
        v = h - d.xanchor[j]; v[2] = 0; sg = 1 if m.jnt_range[j][0] < 0 else -1      # +1: opens clockwise, hinge on the left
        n = sg * np.array((-v[1], v[0], 0)); n = np.round(n / np.linalg.norm(n))      # into the cabinet
        out.append(dict(p=h, yaw=math.atan2(n[1], n[0]), hinge=-sg, lo=P.min(0), hi=P.max(0)))
    return out

def counter_front(s, f, x, z=0.88, lo=-0.9):
    g = np.zeros(1, np.int32); best = 9
    for zz in (0.6, 0.75, 0.88, 0.91):
        for dx in (-0.15, 0, 0.15):
            t = mujoco.mj_ray(s.m, s.d, f.world((x + dx, lo, zz)), f.into, np.array([1, 0, 0, 0, 0, 0], np.uint8), 1, -1, g)
            if t >= 0: best = min(best, lo + t)
    return best

def run_cabinet(L, err=None, pic=False, verbose=True, trace=False, off=(0, 0)):
    s = Scene("OpenCabinet", L); h = door_info(s)
    f = overhead.Frame(*np.mean([k["p"] for k in h], 0)[:2], h[0]["yaw"])
    q = s.d.qpos.copy(); s.d.qpos[s.bq:s.bq + 2] += 50; mujoco.mj_forward(s.m, s.d); cf = counter_front(s, f, 0); s.d.qpos[:] = q
    e = np.zeros(3) if err is None else np.asarray(err, float)
    if ERR: v = np.random.default_rng(int(1000 * SEED + L)).normal(size=3); e = ERR * v / np.linalg.norm(v)
    hs = [f.local(k["p"]) + e for k in h]
    leaves = overhead.cabinet_leaves(hs, h[0]["hinge"])
    if len(leaves) > 1 and ONLY >= 0: leaves = [leaves[int(ONLY)]]
    x = np.mean([l.edge for l in leaves]) if len(leaves) > 1 else leaves[0].edge
    y = min(cf - CLEAR, leaves[0].front - NEAR)
    p = f.world((x + (OFF * leaves[0].sign if len(leaves) == 1 else 0) + off[0], y + off[1], 0)); st = s.stand(p[0], p[1], f.yaw)
    A = overhead.Steady()
    for k in range(300): s.command(A.tick(st)); st = s.step()
    sk = overhead.OpenLeaves(A, f, leaves); n = 0; worst = {}; hist = []
    while sk.status == "busy" and s.tick < TMAX and not st["body"]["fallen"]:
        s.command(sk.tick(st)); st = s.step()
        if trace and s.tick % 60 == 0 and s.tick > 2000:
            hist.append((s.tick, np.round(s.doors_open(), 2), {k: np.round(f.local(A.where(k, overhead.INDEX)[0]), 3) for k in "lr"}, {k: np.round([A.force[k] @ f.right, A.force[k] @ f.into, A.force[k][2]], 1) for k in "lr"}, round(A.margin, 3), np.round(f.local(A.meas.p), 2), {(a[-14:], b[-16:]): round(v) for (a, b), v in s.touching().items() if 'thumb' not in b}))
            if trace > 1: print(*hist[-1], flush=True)
        if pic and s.tick % pic == 0: s.picture(f"/tmp/c{L}_{s.tick}.png", eye=(-0.8, -1.2, 1.7), at=(0, 0.4, 1.3))
    d0 = s.doors_open()
    for k in range(700): s.command(sk.tick(st)); st = s.step()
    r = dict(L=L, ok=s.best >= 500, open=np.round(s.doors_open(), 2), end=np.round(d0, 2), falls=s.falls, bad=s.bad, t=round(s.tick * .002, 1), cf=round(cf - leaves[0].front, 2), margin=round(A.margin, 3))
    if verbose: print(r, *sk.log, sep="\n   ", flush=True)
    return r
if __name__ == "__main__":
    a = [x for x in sys.argv[2:] if not x.startswith("-")]
    for L in map(int, a): run_cabinet(L, pic=250 if "--pic" in sys.argv else 0, trace=2 if "--trace" in sys.argv else 0)
