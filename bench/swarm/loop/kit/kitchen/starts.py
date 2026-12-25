#!/usr/bin/env python3
"""Is the start of a scene sound? No body and no camera.

    starts.py SEED KITCHEN [TASK...]        one JSON line per scene, practice kitchens only
    starts.py --count SEED[,TASK...] KITCHEN...       exam kitchens allowed: prints how many starts are unsound and nothing else

A start is unsound when the robot overlaps furniture, sinks while lying limp for a second, finds no open place to lie, or lies within REACH metres
(along open floor) of a place that has no floor. In kitchen 46 the floor ends 0.4 m from the start, in an open doorway, and a body that stands up steps through it.
Run it with the simulator's Python; EMBODY names the repository."""
import builtins
import collections
import gc
import json
import math
import os
import subprocess
import sys
from pathlib import Path

HELD_OUT, EXAM = set(range(6, 61, 6)), {k for k in range(12, 61) if k % 6 in (3, 5)}
TASKS = ("OpenDrawer", "CloseDrawer", "TurnOnSinkFaucet", "StartCoffeeMachine", "OpenMicrowave", "TurnOnMicrowave", "OpenCabinet", "PickPlaceCounterToSink")
CELL, FAR, REACH = 0.1, 3.0, 0.6         # m: grid, how far the search for a hole goes, how near one makes a start unsound (bodies fell at 0.3 and 0.4, not at 1.3)
OVERLAP, SINK = 0.005, 0.03             # m


class Blind:
    """Stands in for the camera's renderer."""
    def __init__(self, *_, **__): pass
    def update_scene(self, *_, **__): pass
    def render(self): return 0
    def close(self): pass


def scan(seed, kitchen, tasks, style=None):
    """Yields one record per task. The scene is the one visit.py would build for that task alone with this seed."""
    os.environ.setdefault("MUJOCO_GL", "egl")
    embody = Path(os.environ.get("EMBODY", "/home/user/embody"))
    visit = embody / "bench/swarm/kitchens/setup/visit.py"
    out = f"/tmp/starts-{os.getpid()}"
    sys.argv = [str(visit), "--body", str(embody / "bench"), "--layout", str(kitchen), "--seed", str(seed), "--tasks", tasks[0], "--out", out]
    if style is not None:
        sys.argv += ["--style", str(style)]
    g = {"__name__": "visit", "__file__": str(visit)}
    import mujoco
    import robosuite
    make = robosuite.make
    robosuite.make = lambda *x, **k: make(*x, **dict(k, has_offscreen_renderer=False))      # no pictures: a third of the memory
    mujoco.Renderer = Blind
    try:
        exec(compile(visit.read_text().split("box = [")[0], str(visit), "exec"), g)
    except Exception as err:                    # a killed or broken machine doesn't get here
        yield {"kitchen": kitchen, "task": tasks[0], "scene": seed, "unbuildable": f"{type(err).__name__}: {err}"[:200]}
        return
    w, world = g["w"], g["world"]
    import numpy as np
    world.RoboCasaG1World._render_retina = lambda self: None
    for i, task in enumerate(tasks):
        if i:
            w.tasks, w.tasks_done = [task], {}
            w._load_task(0)
        m, d = w.env.sim.model._model, w.env.sim.data._data
        name = lambda geom: m.body(m.geom_bodyid[geom]).name
        robot = np.array([name(q).startswith(("robot0_", "gripper0_")) for q in range(m.ngeom)])
        floor = np.array([bool(builtins.IS_FLOOR(name(q))) for q in range(m.ngeom)])
        solid = [q for q in np.flatnonzero(floor) if m.geom_contype[q]]
        boxes = [(d.geom_xpos[q][:2].copy(), np.abs(d.geom_xmat[q].reshape(3, 3)[:2] @ np.diag(m.geom_size[q])).sum(1)) for q in solid]
        on_floor = lambda x, y: any(abs(x - c[0]) <= h[0] and abs(y - c[1]) <= h[1] for c, h in boxes)
        pelvis = w.mmap["pelvis_body_id"]
        x0, y0, z0 = d.xpos[pelvis]
        deep = max([-c.dist for c in (d.contact[j] for j in range(d.ncon)) if robot[c.geom1] != robot[c.geom2] and not floor[c.geom1] and not floor[c.geom2]], default=0.0)
        hit = np.array([-1], dtype=np.int32)

        def clear(a, b):
            """Can a body pass from a to b? Rays at shin and hip height; the robot itself does not count."""
            step = np.array([b[0] - a[0], b[1] - a[1], 0.0]); far = float(np.linalg.norm(step)); step /= far
            for z in (0.25, 0.6):
                p, left = np.array([a[0], a[1], z]), far
                while left > 0:
                    r = mujoco.mj_ray(m, d, p, step, None, 1, -1, hit)
                    if r < 0 or r > left:
                        break
                    if not robot[hit[0]]:
                        return False
                    p, left = p + step * (r + 0.02), left - r - 0.02
            return True

        best, queue, hole = {(0, 0): 0.0}, collections.deque([(0, 0)]), None
        while queue:                                    # breadth first in steps of one cell, straight ones only
            i0, j0 = queue.popleft()
            gone = best[i0, j0]
            a = (x0 + i0 * CELL, y0 + j0 * CELL)
            if not on_floor(*a):
                hole = [round(gone, 1), round(float(a[0]), 2), round(float(a[1]), 2), round(math.hypot(a[0] - x0, a[1] - y0), 2)]
                break
            for i1, j1 in ((i0 + 1, j0), (i0 - 1, j0), (i0, j0 + 1), (i0, j0 - 1)):
                if (i1, j1) not in best and gone + CELL <= FAR and clear(a, (x0 + i1 * CELL, y0 + j1 * CELL)):
                    best[i1, j1] = gone + CELL
                    queue.append((i1, j1))
        low = z0
        for _ in range(500):
            w.step(); g["clock"].ticks += 1
            low = min(low, d.xpos[pelvis][2])
        why = [n for n, bad in (("overlap", deep > OVERLAP), ("sinks", low < z0 - SINK), ("no open place", w.spawn_moved is None), ("hole", hole is not None and hole[0] <= REACH)) if bad]
        gc.collect()
        yield dict(kitchen=kitchen, style=style if style is not None else kitchen, task=task, scene=seed, layout_used=int(w.env.layout_id) if hasattr(w.env, "layout_id") else None, sound=not why, why=why, hole=hole, overlap=round(float(deep), 4), sank=round(float(z0 - low), 3), moved=w.spawn_moved)
    subprocess.run(["rm", "-rf", out])


if __name__ == "__main__":
    args = sys.argv[1:]
    if args[0] == "--count":
        (seed, *only), bad, n, broken = args[1].split(","), 0, 0, 0
        for k in args[2:]:
            assert int(k) not in HELD_OUT, "held out"
            r = subprocess.run([sys.executable, __file__, "--child", seed, k, *only], capture_output=True, text=True)
            got = [json.loads(x) for x in r.stdout.splitlines() if x.startswith('{"kitchen"')]
            n, bad, broken = n + len(got), bad + sum(not x.get("sound", True) for x in got), broken + len(only or TASKS) - len(got)
        print(f"{bad} of {n} starts unsound, {broken} scenes did not load")
    else:
        child = args[0] == "--child"
        seed, kitchen, *tasks = args[child:]
        assert int(kitchen) not in HELD_OUT and (child or int(kitchen) not in EXAM), "not a practice kitchen"
        for r in scan(int(seed), int(kitchen), tasks or TASKS):
            print(json.dumps(r), flush=True)
