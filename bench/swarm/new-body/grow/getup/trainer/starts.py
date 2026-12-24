"""Make floor starts in the judged world and save them as training states.  python starts.py OUT.npz [scale] [seed] [wedged=5 ...]

open     flat on the back, any heading; a third settled only, the rest nudged for up to 0.5 s with motors off (the bench's own kind)
counter  beside one or two boxes, axis-aligned, robot heading 0; boxes stored with the state
fall     dropped limp from random orientations and joint angles, open floor (prone, side, sitting)
front    soles on or near a cabinet front, 0.68 to 0.92 m from the pelvis, as in most kitchens; sometimes a side counter too
wedged   dropped limp beside boxes, so limbs rest against them
"""
import math, sys
from multiprocessing import Pool
from pathlib import Path
import mujoco
import numpy as np
RIG = Path(__file__).resolve().parent.parent / "kit/rig"
sys.path.insert(0, str(RIG))
from g1_world import World, build_model, QMIN, QMAX  # noqa

HALF = np.array([(1.0, .3, .45), (1.0, .3, .45), (.3, 1.0, .45)])   # box 0 left, box 1 right, box 2 head or foot end
PARK = np.array([[50., 0, .45], [55., 0, .45], [60., 0, .45]])
KINDS = {"open": 0, "counter": 1, "fall": 2, "wedged": 3, "front": 4}


def boxes(rng):
    """Box centres (3 x 3), parked far away when unused. Gaps are from the pelvis start to the face."""
    out = PARK.copy()
    sides = [("left",), ("right",), ("head",), ("foot",), ("left", "head"), ("right", "head"), ("left", "foot"), ("right", "foot"), ("left", "right")][rng.integers(9)]
    for side in sides:
        gap = rng.uniform(.34, .6) if rng.random() < .5 else rng.uniform(.23, .34)
        # an end of the counter may stop beside the body, so slide it along
        if side == "left": out[0] = [rng.uniform(-1.2, 1.4), gap + .3, .45]
        if side == "right": out[1] = [rng.uniform(-1.2, 1.4), -gap - .3, .45]
        if side == "head": out[2] = [-rng.uniform(.68, .85) - .3, rng.uniform(-1, 1), .45]
        if side == "foot": out[2] = [rng.uniform(.95, 1.2) + .3, rng.uniform(-1, 1), .45]
    return out


_world = None


def world(bx):
    """One compiled model per process; only the box positions change."""
    global _world
    if _world is None:
        _world = World(build_model([(*p, *h) for p, h in zip(PARK, HALF)]))
        _world.m.opt.disableflags |= mujoco.mjtDisableBit.mjDSBL_MIDPHASE   # its tree is built at compile time: moved boxes were passed through
    for k in range(3): _world.m.geom_pos[_world.m.geom(f"box{k}").id] = bx[k]
    return _world


def make(job):
    kind, seed = job
    rng = np.random.default_rng(seed)
    bx = boxes(rng) if kind in ("counter", "wedged", "front") else PARK.copy()
    if kind == "front":
        keep = bx[:2].copy() if rng.random() < .3 else PARK[:2]
        bx = PARK.copy(); bx[:2] = keep; bx[2] = [rng.uniform(.68, .92) + .3, rng.uniform(-1, 1), .45]
    w = world(bx)
    d = w.d
    if kind in ("open", "counter", "front"):
        w.reset_floor(yaw=rng.uniform(-math.pi, math.pi) if kind == "open" else rng.normal(0, .08) if kind == "front" else 0.0)
        if rng.random() > .33:
            d.qvel[w.va[:29]] = rng.normal(0, 2.0, 29)
            for _ in range(rng.integers(20, 260)): mujoco.mj_step(w.m, d)
    else:
        q = np.clip(rng.normal(0, .5, 43), QMIN * .8, QMAX * .8); q[29:] = 0
        quat = rng.normal(size=4); quat /= np.linalg.norm(quat)
        w._reset(rng.uniform(.5, .8), quat, q)
        d.ctrl[:] = 0
        for _ in range(rng.integers(400, 700)):
            mujoco.mj_step(w.m, d)
            if kind == "wedged" and np.abs(d.qpos[:2]).max() > 3: return None
    s = np.r_[d.qpos[:7], d.qpos[w.qa[:29]], d.qvel[:6], d.qvel[w.va[:29]], bx.ravel(), KINDS[kind]]
    return s if np.isfinite(s).all() and np.abs(d.qvel).max() < 20 and .03 < d.qpos[2] < .6 else None


if __name__ == "__main__":
    k, seed = float(sys.argv[2]) if len(sys.argv) > 2 else 1, int(sys.argv[3]) if len(sys.argv) > 3 else 1
    more = dict(x.split("=") for x in sys.argv[4:])   # e.g. wedged=5 makes five times as many
    jobs = [(kind, seed * 1000003 + 7919 * KINDS[kind] * 1000 + i) for kind, n in (("open", 400), ("counter", 500), ("fall", 400), ("wedged", 300), ("front", 500)) for i in range(int(n * k * float(more.get(kind, 1))))]
    with Pool(4) as p: r = [x for x in p.map(make, jobs, chunksize=8) if x is not None]
    r = np.array(r); np.savez_compressed(sys.argv[1], s=r)
    print(len(r), {n: int((r[:, -1] == v).sum()) for n, v in KINDS.items()}, "z", r[:, 2].min(), r[:, 2].max())
