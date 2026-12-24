"""Records what the robot would sense while looking at each task's target from 1 m, in kitchens the eye never trained on, for bench_eye.py to replay.

  python record.py OUT [--set test|dev] [--worker 0/3] [--looks 5]
A look: three places 25 cm apart, camera 0.9 to 1.1 m from the target (measured on the floor), about a second at each, swaying a little; arms hang.
Pictures are drawn at twice the size and averaged, which differs from the live renderer by 1.3 grey levels; lidar has the kit's own pattern, density and noise (see PictureLidar).
"""
import argparse
import sys
import time
from pathlib import Path

import scene as S
import mujoco
import numpy as np

sys.path.insert(0, str(S.KIT.parents[1]))
import g1_senses as gs
from rend import Draw
from render import HEAD_FOV, Taker

TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet", "PickPlaceCounterToSink")
KIND = dict(zip(TASKS, ("drawer_handle", "drawer_handle", "lever", "coffee_button", "mw_handle", "mw_start", "door_handle", "object")))
PLACES, TICKS = 3, 500


class PictureLidar(gs.Lidar):
    """The kit's lidar with its rays read off a depth picture drawn from the lidar's own place: a kitchen's fine meshes make real ray casts take over 1 ms each.
    One picture serves a whole 100 ms frame (the robot sways under 2 mm in that time), only rays that end in the head camera's direction are kept,
    and each ray is moved to the centre of the depth pixel it falls in, so its range is exact."""
    W, H, F = 400, 300, 50.0                                               # drawn at twice this

    def __init__(self, sc, draw, cfg, rng):
        super().__init__(sc.m, cfg, rng)
        self.draw, self.cam = draw, sc.cam
        self.hide = np.isin(sc.m.geom_bodyid, [sc.torso])                  # it sits in the head and does not see the trunk
        self.f = self.H / np.tan(np.radians(self.F))

    def sweep(self, d):
        c, n = self.cfg, self.per * self.cfg.slices
        i = self.n + np.arange(n)
        self.n += n
        az, el = 2 * np.pi * ((i * self.GOLD[0]) % 1.0), np.radians(c.elev[0]) + np.radians(c.elev[1] - c.elev[0]) * ((i * self.GOLD[1]) % 1.0)
        unit = lambda a, e: np.stack([np.cos(e) * np.cos(a), np.cos(e) * np.sin(a), np.sin(e)], 1)
        R, p = self.pose(d)
        C = d.cam_xmat[self.cam].reshape(3, 3).copy()
        _, z = self.draw(d, C, p, 2 * self.F, hide=self.hide, size=(self.W, self.H))
        q = unit(az, el) @ R.T @ C
        with np.errstate(all="ignore"):
            x, y = np.floor(self.W - self.f * q[:, 0] / q[:, 2]), np.floor(self.H + self.f * q[:, 1] / q[:, 2])
        k = np.flatnonzero((q[:, 2] < -0.05) & (x >= 0) & (x < 2 * self.W) & (y >= 0) & (y < 2 * self.H))
        x, y = x[k].astype(int), y[k].astype(int)
        real = np.stack([(x + 0.5 - self.W) / self.f, -(y + 0.5 - self.H) / self.f, -np.ones(len(k))], 1)
        far = np.linalg.norm(real, axis=1)
        dist, say = z[y, x] * far, (real / far[:, None]) @ C.T @ R
        s = np.radians(c.angle)
        a_, e_ = np.arctan2(say[:, 1], say[:, 0]) + s * self.rng.standard_normal(len(k)), np.arcsin(np.clip(say[:, 2], -1, 1)) + s * self.rng.standard_normal(len(k))
        a, b = c.noise
        r = dist + self.rng.standard_normal(len(k)) * (a + (b - a) * np.clip((dist - 0.2) / 9.8, 0, 1))
        ok = (dist > c.near) & (dist < c.far) & (self.rng.random(len(k)) > c.drop)
        age = (c.slices - 1 - k * c.slices // n) * c.every / c.slices * gs.DT * 1000.0
        self.parts = [np.concatenate([unit(a_, e_)[ok] * r[ok, None], age[ok, None]], 1).astype(np.float32)]


def targets(sc, task):
    e = sc.env
    name = {"OpenDrawer": lambda: e.drawer.name, "CloseDrawer": lambda: e.drawer.name, "OpenCabinet": lambda: e.fxtr.name, "PickPlaceCounterToSink": lambda: "obj_"}.get(task, lambda: "")()
    return [i for i in range(len(sc.cls)) if S.CLASSES[sc.cls[i]] == KIND[task] and sc.names[i].startswith(name)]


def record(out, layout, style, task, looks, allow):
    path = out / f"{layout}_{style}_{task}.npz"
    if path.exists():
        return
    t0 = time.time()
    rng = np.random.default_rng([layout, style, TASKS.index(task)])
    sc = S.Scene(layout, style, 777 + 100 * TASKS.index(task), task=task, allow=allow)
    m, d = sc.m, sc.d
    tk = Taker.__new__(Taker)                                              # only its choice of where to stand is wanted here
    tk.s, tk.rng, tk.vis = sc, rng, np.array([0, 1, 1, 0, 0, 0], np.uint8)
    own = targets(sc, task)
    assert own, "no target"
    draw = Draw(m, PictureLidar.W, PictureLidar.H)                         # one for picture and lidar: each holds a copy of every texture
    lid = PictureLidar(sc, draw, gs.LidarCfg(), np.random.default_rng([7, layout, style, TASKS.index(task)]))
    rec = dict(img=[], img_at=[], lidar=[], lidar_at=[], state=[], state_at=[], look=[], parts=[], cam=[])
    tick = 0
    for look in range(looks):
        k = int(rng.choice(own))
        side = rng.permutation([-0.25, 0.0, 0.25])
        first = None
        for place in range(PLACES):
            got = tk.head(k, near=rng.uniform(0.9, 1.1), reach=False, tries=60)
            if got is None:
                break
            base, qp = d.qpos[sc.base:sc.base + 7].copy(), d.qpos[sc.qa].copy()
            if first is not None:                                          # the later places stand beside the first, facing the same thing
                P = sc.where()[0][k]
                here = first[0].copy()
                to = P[:2] - here[:2]
                turn = 0.25 * (1 if place == 1 else -1) / np.linalg.norm(to)
                c, s_ = np.cos(turn), np.sin(turn)
                here[:2] = P[:2] - np.array([[c, -s_], [s_, c]]) @ to
                z = np.array([np.cos(turn / 2), 0, 0, np.sin(turn / 2)])
                q4 = np.zeros(4)
                mujoco.mju_mulQuat(q4, z, first[0][3:7])
                here[3:7] = q4
                sc.set_robot(np.zeros(43), [0, 0, -9], [1, 0, 0, 0])
                if tk.free(here[:2]):
                    base, qp = here, first[1]
            else:
                first = (base.copy(), qp.copy())
            ph = rng.uniform(0, 6, 4)
            start = tick
            for t in range(tick, tick + TICKS + 1, 5):
                w = (t - tick) * 0.002 * 2 * np.pi * 0.7
                pos = base[:3] + 0.004 * np.sin(w + ph[:3])
                a = 0.006 * np.sin(w * 1.3 + ph[3])
                q4 = np.zeros(4)
                mujoco.mju_mulQuat(q4, np.array([np.cos(a / 2), 0, np.sin(a / 2), 0]), base[3:7])
                sc.set_robot(qp, pos, q4)
                rec["state"].append(np.concatenate([pos, q4, qp]).round(4))
                rec["state_at"].append(t)
                j = (t - tick) % 50 // 5
                if t < tick + TICKS:
                    if j == 5:
                        lid.sweep(d)
                    if j == 9:
                        rec["lidar"].append(lid.frame())
                        rec["lidar_at"].append(t)
                if t in (tick + TICKS - 100, tick + TICKS - 50, tick + TICKS):
                    rec["img"].append(draw(d, d.cam_xmat[sc.cam].reshape(3, 3).copy(), d.cam_xpos[sc.cam].copy(), HEAD_FOV, size=(320, 240))[0])
                    rec["img_at"].append(t)
            tick += TICKS + 200
            rec["look"].append((look, place, k, start))
            P, N, L = sc.where()
            rec["parts"].append(np.concatenate([sc.cls[:, None], P, N, L, sc.half[:, None]], 1))
    draw.close()
    if rec["look"]:
        n = [len(f) for f in rec["lidar"]]
        rec["lidar"], rec["lidar_n"] = np.concatenate(rec["lidar"]), n
        rec.pop("cam")
        np.savez(path.with_suffix(".tmp.npz"), names=np.array(sc.names), own=own, task=task, **{a: np.array(b) for a, b in rec.items()})
        path.with_suffix(".tmp.npz").rename(path)
    print(path.name, len(rec["look"]), "places", round(time.time() - t0), "s", time.strftime("%H:%M:%S"), flush=True)


if __name__ == "__main__":
    import os
    ap = argparse.ArgumentParser()
    ap.add_argument("out")
    ap.add_argument("--set", default="test")
    ap.add_argument("--worker", default="0/1")
    ap.add_argument("--looks", type=int, default=5)
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    me, of = map(int, a.worker.split("/"))
    rooms = [(k, k) for k in S.TEST] if a.set == "test" else [(9, 45), (45, 9), (9, 9), (45, 45)]
    for i, (room, task) in enumerate((r, t) for r in rooms for t in TASKS):
        if i % of == me:
            if os.fork() == 0:
                try:
                    record(out, *room, task, a.looks, S.TEST if a.set == "test" else S.TRAIN)
                except Exception as e:
                    print("FAILED", room, task, type(e).__name__, str(e)[:300], flush=True)
                sys.stdout.flush()
                os._exit(0)
            os.wait()
