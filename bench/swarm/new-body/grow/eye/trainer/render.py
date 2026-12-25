"""Takes labelled pictures in training kitchens.  python render.py OUT --worker 0/4 --kitchens 400 [--split test]

One .npz-free folder per kitchen: head.npy (N,240,320,3), headz.npy (N,120,160) depth in 0.2 mm, wrist.npy (N,120,216,3), wristz.npy (N,60,108),
and labels.npz: rows (image, class, u, v, depth, normal 3, long half axis 3, half height, seen, target) in camera axes (x right, y up, z back);
*_pose: camera axes and place in the world, floor at z = 0.
"""
import argparse
import json
import os
import signal
import sys
import time
from pathlib import Path

import scene as S                                                      # first: it chooses the renderer
import mujoco
import numpy as np
from rend import Draw

HEAD_FOV, WRIST_FOV = 89.24112750655473, 58.0
WRIST_POS, WRIST_AIM = np.array([0.02, -0.02, 0.075]), np.array([0.165, -0.03, 0.0])
WANT = dict(drawer_handle=10, door_handle=13, appliance_handle=3, mw_handle=11, mw_start=10, mw_stop=3, coffee_button=16, lever=12, spout=2, sink=9, object=20)
# the wrist picture is 212 wide; two grey columns either side make it 216, a multiple of eight


def look(pos, aim, up):
    z = pos - aim
    z = z / np.linalg.norm(z)
    x = np.cross(up, z)
    x /= np.linalg.norm(x)
    return np.stack([x, np.cross(z, x), z], 1)


def quat(R):
    q = np.zeros(4)
    mujoco.mju_mat2Quat(q, np.ascontiguousarray(R).ravel())
    return q


def rot(axis, a):
    c, s = np.cos(a), np.sin(a)
    return {"x": np.array([[1, 0, 0], [0, c, -s], [0, s, c]]), "y": np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]), "z": np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]])}[axis]


class Taker:
    def __init__(self, sc, rng):
        self.s, self.rng = sc, rng
        self.draw = Draw(sc.m, 320, 240)                                  # one for both cameras: each holds a copy of every texture
        m = sc.m
        self.tex, self.rgba, self.head_light = m.mat_texid.copy(), m.mat_rgba.copy(), (m.vis.headlight.ambient.copy(), m.vis.headlight.diffuse.copy())
        self.fixmat = sorted({int(m.geom_matid[g]) for g in range(m.ngeom) if not sc.robot[g] and m.geom_matid[g] >= 0 and m.geom_group[g] == 1})
        self.flat = [t for t in range(m.ntex) if m.tex_type[t] == 0]
        self.vis = np.array([0, 1, 1, 0, 0, 0], np.uint8)

    def paint(self, plain=False):
        m, r = self.s.m, self.rng
        m.mat_texid[:], m.mat_rgba[:] = self.tex, self.rgba
        m.vis.headlight.ambient[:], m.vis.headlight.diffuse[:] = self.head_light
        if plain or r.random() < 0.35:
            return
        for k in self.fixmat:
            if r.random() < 0.25:
                m.mat_rgba[k, :3] = np.clip(self.rgba[k, :3] * r.uniform(0.45, 1.25, 3), 0, 1)
            if r.random() < 0.10 and self.flat:
                old = m.mat_texid[k]
                m.mat_texid[k] = np.where((old >= 0) & np.isin(old, self.flat), r.choice(self.flat), old)
        m.vis.headlight.ambient[:] = self.head_light[0] * r.uniform(0.5, 2.0)
        m.vis.headlight.diffuse[:] = self.head_light[1] * r.uniform(0.7, 1.3)

    def joints(self, reach):
        s, r = self.s, self.rng
        q = np.zeros(43)
        if reach:                                                          # arms anywhere, sparing the ends of their range
            mid, half = (s.lo + s.hi) / 2, (s.hi - s.lo) / 2
            q[15:] = (mid + half * r.uniform(-0.75, 0.75, 43))[15:]
        else:                                                              # arms hanging or folded, as when walking and looking
            q[15:29] = np.tile([0.2, 0.15, 0, 0.7, 0, 0, 0], 2) * [1, 1, 1, 1, 1, 1, 1, 1, -1, 1, 1, 1, 1, 1] + r.normal(0, 0.2, 14)
            q[29:] = r.uniform(0, 1, 14) * np.where(np.abs(s.lo[29:]) > s.hi[29:], s.lo[29:], s.hi[29:]) * 0.6
        q[:6], q[6:12] = [-0.2, 0, 0, 0.4, -0.2, 0], [-0.2, 0, 0, 0.4, -0.2, 0]
        return np.clip(q, s.lo, s.hi)

    def free(self, xy):
        """Is there bare floor for a body here? Asked with the robot out of the way."""
        s, hit = self.s, np.zeros(1, np.int32)
        for dx, dy in ((0, 0), (0.13, 0), (-0.13, 0), (0, 0.13), (0, -0.13)):
            p = np.array([xy[0] + dx, xy[1] + dy, 1.35])
            r = mujoco.mj_ray(s.m, s.d, p, np.array([0, 0, -1.0]), self.vis, 1, -1, hit)
            if r < 0 or abs(p[2] - r) > 0.03:
                return False
        return True

    # ------------------------------------------------------------ choosing a view
    def head(self, k, near=None, reach=None, tries=30):
        """Stand somewhere sensible and have part k in the picture. `near`: horizontal distance camera to part."""
        s, r = self.s, self.rng
        for _ in range(tries):
            s.set_robot(np.zeros(43), [0, 0, -9], [1, 0, 0, 0])
            P, N, _ = s.where()
            p, n = P[k], N[k].copy()
            if abs(n[2]) > 0.6 or np.linalg.norm(n[:2]) < 0.2:
                a = r.uniform(-np.pi, np.pi)
                n = np.array([np.cos(a), np.sin(a), 0])
            far = near if near else np.exp(r.uniform(np.log(0.4), np.log(2.2)))
            a = np.arctan2(n[1], n[0]) + (r.uniform(-0.35, 0.35) if near else r.triangular(-1.1, 0, 1.1))
            cam = p[:2] + far * np.array([np.cos(a), np.sin(a)])
            yaw = np.arctan2(p[1] - cam[1], p[0] - cam[0]) + (r.uniform(-0.25, 0.25) if near else r.normal(0, 0.25) if r.random() < 0.7 else r.uniform(-0.8, 0.8))
            q = self.joints((r.random() < 0.4) if reach is None else reach)
            q[12], q[13] = r.normal(0, 0.12), r.normal(0, 0.03)
            f = np.array([np.cos(yaw), np.sin(yaw)])
            if not self.free(cam - 0.09 * f):
                continue
            for _ in range(8):
                q[14] = r.uniform(-0.45, 0.3) if p[2] > 1.05 else r.uniform(-0.2, 0.4)
                R = rot("z", yaw - q[12]) @ rot("y", r.normal(0.02, 0.05)) @ rot("x", r.normal(0, 0.03))
                s.set_robot(q, [cam[0] - 0.08 * f[0], cam[1] - 0.08 * f[1], r.uniform(0.66, 0.80)], quat(R))
                Rc, pc = s.d.cam_xmat[s.cam].reshape(3, 3).copy(), s.d.cam_xpos[s.cam].copy()
                c = Rc.T @ (p - pc)
                t = np.tan(np.radians(HEAD_FOV) / 2)
                if c[2] < 0 and abs(c[1] / c[2]) < t * 0.93 and abs(c[0] / c[2]) < t * 4 / 3 * 0.93:
                    return Rc, pc
        return None

    def hand(self, k, tries=30):
        """Hold a wrist camera before part k; the rest of the body goes wherever that puts it."""
        s, r = self.s, self.rng
        for _ in range(tries):
            q = self.joints(True)
            w = int(r.integers(2))
            sign = 1 - 2 * w
            s.set_robot(q, [0, 0, 0], [1, 0, 0, 0])
            P, N, _ = s.where()
            b = s.wrist[w]
            Rb, pb = s.d.xmat[b].reshape(3, 3).copy(), s.d.xpos[b].copy()
            flip = np.array([1, sign, 1.0])
            Rl = look(WRIST_POS * flip, WRIST_AIM * flip, np.array([0, 0, 1.0]))
            Rrel, prel = Rb @ Rl, pb + Rb @ (WRIST_POS * flip)
            p, n = P[k], N[k]
            away = n + r.normal(0, 0.45, 3) + ([0, 0, 0.35] if s.cls[k] in (S.C["lever"], S.C["spout"], S.C["object"], S.C["sink"]) else [0, 0, 0])
            away /= np.linalg.norm(away)
            far = np.exp(r.uniform(np.log(0.09), np.log(0.7)))
            pc = p + far * away
            if pc[2] < 0.05:
                continue
            up = rot("x", r.normal(0, 0.8)) @ rot("y", r.normal(0, 0.8)) @ np.array([0, 0, 1.0])
            Rc = look(pc, p + r.normal(0, 0.18 * far, 3), up)
            R = Rc @ Rrel.T
            s.set_robot(q, pc - R @ prel, quat(R))
            return Rc, pc
        return None

    # ------------------------------------------------------------ taking and labelling it
    def take(self, kind, Rc, pc, target):
        s = self.s
        fov = HEAD_FOV if kind == "head" else WRIST_FOV
        w, h = (320, 240) if kind == "head" else (212, 120)
        rgb, z = self.draw(s.d, Rc, pc, fov, size=(w, h))
        foc = h / 2 / np.tan(np.radians(fov) / 2)
        P, N, L = s.where()
        q = (P - pc) @ Rc
        zc = -q[:, 2]
        with np.errstate(all="ignore"):
            u, v = w / 2 + foc * q[:, 0] / zc, h / 2 - foc * q[:, 1] / zc
        rows = []
        for i in np.flatnonzero((zc > 0.04) & (zc < 3.6) & (u > 1) & (u < w - 1) & (v > 1) & (v < h - 1)):
            cls = S.CLASSES[s.cls[i]]
            n = N[i]
            if cls == "object":
                seen, close = self.thing(i, P[i], pc), True
            else:
                x, y = int(u[i] * 2), int(v[i] * 2)
                win = z[max(0, y - 2):y + 3, max(0, x - 2):x + 3]
                slack = dict(lever=0.02, spout=0.03, door=0.035).get(cls, 0.025) + 0.01 * zc[i]
                front = float(win.max())
                seen, close = front > zc[i] - slack, front > zc[i] - 0.15
                if cls not in ("lever", "spout", "sink", "sink_corner", "object") and n @ (pc - P[i]) < 0.12 * np.linalg.norm(pc - P[i]):
                    seen = close = False                                   # looked at from behind or edge on
            if seen or close and cls != "object" or cls == "object" and self.last > 0:
                rows.append((s.cls[i], u[i], v[i], zc[i], *(Rc.T @ n), *(Rc.T @ L[i]), s.half[i], float(seen), float(i == target)))
        if kind == "wrist":
            rgb = np.pad(rgb, ((0, 0), (2, 2), (0, 0)), constant_values=127)
            z = np.pad(z, ((0, 0), (4, 4)), constant_values=9.0)
            rows = [(r[0], r[1] + 2, *r[2:]) for r in rows]
        return rgb, np.minimum(z[1::4, 1::4] * 5000, 65535).astype(np.uint16), rows

    def thing(self, i, p, pc):
        """A loose thing counts as seen when two of five lines of sight end on it."""
        s = self.s
        b, size = next((b, h) for k, b, h in s.things if k == i)
        R, hit, n = s.d.xmat[b].reshape(3, 3), np.zeros(1, np.int32), 0
        for e in ((0, 0, 0), (0.5, 0, 0), (-0.5, 0, 0), (0, 0.5, 0), (0, -0.5, 0), (0, 0, 0.6)):
            a = p + R @ (size * e) - pc
            f = np.linalg.norm(a)
            r = mujoco.mj_ray(s.m, s.d, pc, a / f, self.vis, 1, s.torso, hit)
            n += r > 0 and s.m.geom_bodyid[hit[0]] == b
        self.last = n
        return n >= 2


def kitchen(out, layout, style, seed, heads, wrists, allow):
    rng = np.random.default_rng([seed, layout, style])
    t0 = time.time()
    sc = S.Scene(layout, style, seed, allow=allow)
    t1 = time.time()
    tk = Taker(sc, rng)
    names, w = list(WANT), np.array(list(WANT.values()), float)
    got = {"head": ([], [], []), "wrist": ([], [], [])}
    rows = {"head": [], "wrist": []}
    plan = ["head"] * heads + ["wrist"] * wrists
    rng.shuffle(plan)
    for j, kind in enumerate(plan):
        if j % 6 == 0:
            sc.shuffle(rng)
            tk.paint()
        cls = names[rng.choice(len(w), p=w / w.sum())]
        pool = np.flatnonzero(sc.cls == S.C[cls])
        if not len(pool):
            continue
        k = int(rng.choice(pool))
        view = (tk.head if kind == "head" else tk.hand)(k)
        if view is None:
            continue
        rgb, z, lab = tk.take(kind, *view, k)
        n = z[z > 0]
        if kind == "head" and np.mean(z < 600) > 0.35:                     # pressed against something
            continue
        rows[kind] += [(len(got[kind][0]), *r) for r in lab]
        got[kind][0].append(rgb)
        got[kind][1].append(z)
        got[kind][2].append([*view[0].ravel(), *view[1]])
    tmp = out / f".{layout}_{style}_{seed}"
    tmp.mkdir(parents=True, exist_ok=True)
    for kind in got:
        np.save(tmp / f"{kind}.npy", np.stack(got[kind][0]))
        np.save(tmp / f"{kind}z.npy", np.stack(got[kind][1]))
    np.savez(tmp / "labels.npz", **{k: np.array(v, np.float32) for k, v in rows.items()}, **{k + '_pose': np.array(got[k][2], np.float32) for k in got})
    tmp.rename(out / tmp.name[1:])
    tk.draw.close()
    sc.close()
    print(json.dumps(dict(layout=layout, style=style, seed=seed, heads=len(got["head"][0]), wrists=len(got["wrist"][0]), load=round(t1 - t0, 1), total=round(time.time() - t0, 1), at=time.strftime("%H:%M:%S"))), flush=True)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--worker", default="0/1")
    ap.add_argument("--kitchens", type=int, default=400)
    ap.add_argument("--heads", type=int, default=90)
    ap.add_argument("--wrists", type=int, default=30)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--mix", action="store_true", help="mixed styles, see styles.py")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    me, of = map(int, a.worker.split("/"))
    order = np.random.default_rng(1)
    jobs = [(int(order.choice(S.TRAIN)), int(order.choice(S.TRAIN)), i) for i in range(5000)]
    for l, s, i in jobs[a.start:a.start + a.kitchens]:
        if i % of != me or (out / f"{l}_{s}_{i}").exists():
            continue
        if os.fork() == 0:                                                 # a process each: the simulator keeps memory it should give back
            signal.alarm(75)                                               # some mixes never finish being built
            try:
                if a.mix:
                    import styles
                    if {l, s} & set(styles.DEV):
                        os._exit(0)
                    r = np.random.default_rng([77, i])
                    styles.use(styles.mix(r))
                    styles.stretch(r)
                kitchen(out, l, s, i, a.heads, a.wrists, S.TRAIN)
            except Exception as e:
                print("FAILED", l, s, i, type(e).__name__, str(e)[:200], flush=True)
            sys.stdout.flush()
            os._exit(0)
        os.wait()
