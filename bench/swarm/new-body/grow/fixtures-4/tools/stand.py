"""stand.py SKILL LAYOUTS [--seeds n] [--sigma s] [--v] [--trace n] [--set K=V]   from the stance, legs planted, in frozen kitchens. Stand-in eye."""
import argparse, json, math, os, sys, time
os.environ.setdefault("MUJOCO_GL", "egl"); os.environ.setdefault("OMP_NUM_THREADS", "1"); os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
from multiprocessing import Pool
import numpy as np
TASK = {"open_microwave": "OpenMicrowave", "press_microwave": "TurnOnMicrowave"}
HANG = np.array((-0.30, 0, 0, 0.62, -0.32, 0) * 2 + (0, 0, 0) + (0.6, 0.5, 0, .95, 0, 0, 0) + (0.6, -0.5, 0, .95, 0, 0, 0) + (0,) * 14)      # arms tucked, as walking leaves them
def geo(f):
    c = f.meta; rot = c["rot"]; into = np.round([-math.sin(rot), math.cos(rot), 0]); right = np.array([into[1], -into[0], 0]); return into, right
def touching(f):
    import mujoco
    m, d, out, w = f.m, f.d, {}, np.zeros(6)
    for i in range(d.ncon):
        a, b = d.contact.geom[i]; ra, rb = f.robot[m.geom_bodyid[a]], f.robot[m.geom_bodyid[b]]
        if not (ra or rb): continue
        if not ra: a, b, ra, rb = b, a, rb, ra
        if f.foot[a] and not rb and "floor" in m.geom(b).name + m.body(m.geom_bodyid[b]).name: continue
        mujoco.mj_contactForce(m, d, i, w); n = lambda g: (m.geom(g).name or m.body(m.geom_bodyid[g]).name)[-26:] if not f.robot[m.geom_bodyid[g]] else m.body(m.geom_bodyid[g]).name.replace("robot0_", "").replace("gripper0_", "")
        k = n(a) + "|" + n(b); out[k] = round(out.get(k, 0) + float(w[0]), 1)
    return {k: v for k, v in out.items() if v > 1}
def run(job):
    a, L, seed = job
    sys.path[:0] = ["/root/w/fx", a.body]; os.environ["G1_SPEC"] = a.body + "/spec.json"
    from frozen import Frozen
    import mujoco, importlib; mod, cls = {'open_microwave': ('microwave', 'Microwave'), 'press_microwave': ('mw_button', 'StartButton')}[a.skill]; C = getattr(importlib.import_module(mod), cls); from steady import Steady; from contract import Watch
    np.set_printoptions(precision=3, suppress=True, linewidth=220)
    for kv in a.set:
        k, v = kv.split("="); setattr(C, k, eval(v))
    for kv in a.low:
        k, v = kv.split("="); assert 1 or k in C.LOW_DOOR, k; C.LOW_DOOR[k] = eval(v)
    f = Frozen(f"/root/w/snap/{TASK[a.skill]}-{L}-777"); rng = np.random.default_rng(1000 * L + seed)
    p, h = f.target(); into, right = geo(f); yaw = math.atan2(into[1], into[0])
    e = rng.normal(size=3); e *= a.sigma / math.sqrt(3)
    if a.err: e = np.stack((right, into, (0, 0, 1.)), 1) @ [float(x) for x in a.err.split(",")]
    spot = p + e
    x, y, _ = C.stance(a.skill, spot, yaw); g = [float(v) for v in a.off.split(',')]; x += rng.normal(0, .012); y += rng.normal(0, .012); x, y = np.array((x, y)) + g[0] * right[:2] - g[1] * into[:2]; yaw += g[2]
    d, m = f.d, f.m
    if a.counter:                                            # a counter along the robot's right side: m right of the bar, its height
        far, top = map(float, a.counter.split(","))
        w = max((g for g in range(m.ngeom) if m.geom_type[g] == 6 and m.geom_contype[g] and m.body_weldid[m.geom_bodyid[g]] == 0), key=lambda g: np.linalg.norm(d.geom_xpos[g][:2] - p[:2]))
        m.opt.disableflags |= int(mujoco.mjtDisableBit.mjDSBL_MIDPHASE)
        c = p + right * (far + .3) - into * 1.0; c[2] = top / 2; b = m.geom_bodyid[w]; B = d.xmat[b].reshape(3, 3)
        m.geom_pos[w] = B.T @ (c - d.xpos[b]); q = np.zeros(4); mujoco.mju_mat2Quat(q, (B.T @ np.stack((right, into, (0, 0, 1.)), 1)).ravel()); m.geom_quat[w] = q; m.geom_sameframe[w] = 0; m.geom_contype[w] = m.geom_conaffinity[w] = 1
        m.geom_size[w] = .3, .9, top / 2; m.geom_rbound[w] = np.linalg.norm(m.geom_size[w]); m.geom_aabb[w] = [0, 0, 0, .3, .9, top / 2]
    d.qpos[f.bq:f.bq + 3] = x, y, .8; d.qpos[f.bq + 3:f.bq + 7] = math.cos(yaw / 2), 0, 0, math.sin(yaw / 2); d.qpos[f.qa] = HANG; d.qvel[:] = 0
    mujoco.mj_kinematics(m, d); d.qpos[f.bq + 2] -= min(d.xpos[f.meta[k]][2] for k in ("l_foot_body", "r_foot_body")) - .037; mujoco.mj_forward(m, d)
    A = Steady(); s = f.step(); good = [0]
    for _ in range(200): f.apply(A.tick(s)); s = f.step()
    H = C(A); H.start(a.skill, spot, yaw, lambda: good[0] > 0); W = Watch(H.PHASES); H.missed = []; cost = n = 0; t0 = time.time(); peak = 0; out = []
    F = np.stack((right, into, (0, 0, 1.)), 1)
    while f.tick < a.cap * 500 and f.hold < 500 and not f.falls:
        t = time.perf_counter(); H.tick(s); c = A.tick(s); cost += time.perf_counter() - t; n += 1
        if H.status == "busy":
            r = W.tick(H.phase, {"down": f.falls > 0, "success": good[0] > 0, **H.facts()})
            if r and not r["kept"]: H.missed.append(r["phase"]); H.log.append({"MISS": r, **H.numbers()} if a.v else {})
        f.apply(c); s = f.step(); good[0] = good[0] + 1 if s["task"]["success"] else 0; peak = max(peak, f.progress())
        if a.trace and f.tick % a.trace == 0 and f.tick * .002 >= a.since:
            out.append(f"{L} {f.tick*.002:.2f} prog {f.progress():.3f} l {H.tip('l')} r {H.tip('r')} fl {H.feel('l')} fr {H.feel('r')} margin {getattr(A,'margin',0):.3f} {touching(f)}")
        if a.pic and f.tick % a.pic == 0 and f.tick * .002 >= a.since:
            from shot import shot
            shot(f, f"/tmp/p{L}_{f.tick:05d}.jpg", F, p, eval(a.eye), (0, -.2, -.15))
        if H.status == "failed" and a.stop: break
    r = dict(layout=L, seed=seed, held=f.hold >= 500, s=round(f.tick * .002, 1), falls=int(f.falls), invalid=int(f.invalid), peak=round(peak, 2), end=round(f.progress(), 2), status=H.status, why=H.why, tries=H.tries, missed=H.missed, ms=round(1e3 * cost / n, 2),
             err=(F.T @ e * 100).round(1).tolist(), real=round(time.time() - t0, 1))
    return r, H.log, out
if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("skill"); ap.add_argument("layouts"); ap.add_argument("--seeds", type=int, default=1); ap.add_argument("--first", type=int, default=0); ap.add_argument("--sigma", type=float, default=.02)
    ap.add_argument("--err", default=""); ap.add_argument("--off", default="0,0,0", help="stand this far right (m), back (m), turned left (rad) of the stance"); ap.add_argument("--cap", type=float, default=25); ap.add_argument("--v", action="store_true"); ap.add_argument("--trace", type=int, default=0); ap.add_argument("--pic", type=int, default=0); ap.add_argument("--eye", default="(-1.0,-1.2,.35)"); ap.add_argument("--since", type=float, default=0); ap.add_argument("--body", default="/root/w/m"); ap.add_argument("--counter", default=""); ap.add_argument("--stop", type=int, default=1); ap.add_argument("--set", nargs="*", default=[]); ap.add_argument("--low", nargs="*", default=[])
    a = ap.parse_args(); jobs = [(a, int(L), s) for L in a.layouts.split(",") for s in range(a.first, a.first + a.seeds)]; assert all(j[1] % 6 for j in jobs), "held out"; rows = []
    with Pool(min(4, len(jobs)), maxtasksperchild=4) as P:
        for r, log, out in P.imap_unordered(run, jobs):
            rows.append(r); print(json.dumps(r), flush=True)
            open(f'/tmp/tr{r["layout"]}_{r["seed"]}.txt','w').write('\n'.join(out))
            if a.v:
                for e in log: print("    ", e)
    print(f"held {sum(r['held'] for r in rows)}/{len(rows)} falls {sum(r['falls'] for r in rows)}")
