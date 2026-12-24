"""Play seeds in the plain kitchen and measure how well the hand is aimed.

    python play.py --body DIR --seeds 0-15 --out runs/dev-blind.jsonl [--wrist] [--jobs 4]

One line per seed: the receipt, every event, and per attempt where the hand believed the object stood against where it stood.
The truth is read from the simulator for the record only; the body never sees it.
With --wrist the camera of the working hand is drawn only while the body wants a picture (`wrist_wants`), because drawing costs more than the
physics. Pictures nobody looks at change nothing: they touch neither the physics nor another sense's noise.
With --off D the head camera sees every loose object D m beside where it stands, in a direction drawn from the seed: a head camera knocked out
of line, or a thing moved since it was last looked at.
With --level the head camera sits exactly where the body computes it. In plain_kitchen.py the torso link lies 10 mm lower than in the body's own
model of itself, so without this every head sighting carries that error.
"""
import argparse
import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")          # before anything imports mujoco
HERE = Path(__file__).resolve().parent
sys.path.insert(0, os.environ.get("SENSORS", str(HERE.parent / "sensors")))


def seeds(text):
    out = []
    for part in text.split(","):
        a, _, b = part.partition("-")
        out += range(int(a), int(b or a) + 1)
    return out


class Watch:
    """Per attempt: aim (believed minus true object place, m, in the counter's axes: x along it, y into it) at the start, when the
    hand has felt the worktop, and at the first touch between hand and object; and what the sweep did to the object."""

    def __init__(self, world):
        import mujoco
        self.mj, self.w, self.tries, self.now = mujoco, world, [], None
        m, self.hand = world.m, {}
        for i, b in enumerate(world.hands):
            for g in range(m.ngeom):
                k = m.geom_bodyid[g]
                while k and k != b:
                    k = m.body_parentid[k]
                if k == b:
                    self.hand[g] = i

    def places(self):
        return [self.w.d.xpos[b].copy() for b in self.w.things]

    def aim(self, task):
        f, o = task.servo.frame, task.servo.offset
        x, y, _ = f.into(tuple(self.places()[self.now["thing"]]))
        seen = getattr(task.ctx.wrist, "believes", None)
        if seen:                            # the wrist camera's word for it; the servo's frame then also holds the clearance beside the thing
            u, v, _ = f.into((*seen, f.z))
            return [round(u - x, 4), round(v - y, 4)]
        return [round(o[0] - x, 4), round(o[1] - y, 4)]

    def __call__(self, w, state, bet, task):
        if task.acting is None:
            if self.now:
                self.now["object_end"] = [round(float(v), 3) for v in self.places()[self.now["thing"]]]
                self.now = None
            return
        s = task.servo
        if self.now is None:
            f = s.frame
            d = [math.hypot(p[0] - f.x, p[1] - f.y) for p in self.places()]
            t = d.index(min(d))
            self.now = {"tick": w.tick, "id": task.acting, "side": s.side, "scene": task.scene, "thing": t, "on_target": t == 0,
                        "object": [round(float(v), 3) for v in self.places()[t]], "contact": None}
            self.now["aim_start"] = self.aim(task)
            self.tries.append(self.now)
        n = self.now
        if "aim_down" not in n and "probe" in s.seg:
            n["aim_down"] = self.aim(task)
        if "aim_sweep" not in n and "along" in s.seg or "aim_sweep" not in n and "by" in s.seg and abs(s.seg["by"][0]) > 0.05:
            n["aim_sweep"] = self.aim(task)
            x, y, _ = s.frame.into(tuple(self.places()[n["thing"]]))
            n["hand_from_object"] = [round(s.meas[0] - x, 4), round(s.meas[1] - y, 4)]
        if n["contact"] is None:
            for i in range(w.d.ncon):
                c = w.d.contact[i]
                for a, b in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                    if a in self.hand and w.m.geom_bodyid[b] in w.things and w.m.geom_bodyid[b] == w.things[n["thing"]]:
                        x, y, _ = s.frame.into(tuple(self.places()[n["thing"]]))
                        verb = next((v for v in ("park", "probe", "to", "arc", "by", "hold") if v in s.seg), "?")
                        n["contact"] = {"tick": w.tick, "step": s.i, "verb": verb, "aim": self.aim(task),
                                        "hand": [round(s.meas[0] - x, 4), round(s.meas[1] - y, 4)]}
                        return


def misplace(world, eye, seed, off):
    import numpy as np
    r, true = np.random.default_rng([seed, 51]), eye.shoot
    turn = r.uniform(-math.pi, math.pi, len(world.things))

    def shoot(seq):
        x, keep = world.d.xpos, world.d.xpos.copy()
        for b, a in zip(world.things, turn):
            x[b, :2] += off * math.cos(a), off * math.sin(a)
        true(seq)
        x[:] = keep
    world.on_frame = [shoot]


def level(world, eye):
    """Take the head camera's place from the body's own kinematics at the true pose: no error between the two is left."""
    from robot_core import Kin
    from vision import CAM_POS
    drawn = eye.camera

    def camera():
        d = world.d
        kin = Kin(d.qpos[world.qa].tolist(), tuple(d.qpos[world.bq + 3:world.bq + 7]), tuple(d.qpos[world.bq:world.bq + 3]))
        C = d.xpos[world.pelvis].copy()
        C[:] = kin.point("torso", CAM_POS)
        return drawn()[0], C
    eye.camera = camera


def one(a):
    from g1_senses import SenseCfg
    from plain_kitchen import PlainKitchen, Player
    out = tempfile.mkdtemp(dir="/dev/shm") if a.wrist else None
    w = PlainKitchen(a.seed, ("wrist",) if a.wrist else (), out_dir=out, cfg=SenseCfg())
    p = Player(w, a.body, a.seed)
    task = p.body.ctx.modules["task"]
    look = Watch(w)
    if a.level:
        level(w, p.body.ctx.modules["eye"].net)
    if a.off:
        misplace(w, p.body.ctx.modules["eye"].net, a.seed, a.off)
    if a.wrist:
        aim, cam, draw = p.body.ctx.modules.get("wrist"), w.rig.wrist, w.rig.wrist.shoot
        blank = None

        def shoot(d, side):
            nonlocal blank
            if aim is None or aim.wants(side):
                return draw(d, side)
            if blank is None:
                import numpy as np
                h, wd = cam.cfg.size[::-1]
                blank = np.zeros((h, wd, 3), np.uint8), np.zeros((h, wd), np.uint16)
            return blank
        cam.shoot = shoot
    out_ = p.run(a.seconds, watch=lambda w, s, b: look(w, s, b, task))
    w.close()
    line = {"seed": a.seed, "wrist": a.wrist, "off": a.off, "level": a.level, **out_, "attempts": look.tries, "events": [[t, k, v] for t, k, v in p.log]}
    print(json.dumps(line, default=float))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--body", required=True)
    ap.add_argument("--seeds", default="0")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--wrist", action="store_true")
    ap.add_argument("--level", action="store_true")
    ap.add_argument("--off", type=float, default=0.0)
    ap.add_argument("--seconds", type=float, default=90)
    ap.add_argument("--jobs", type=int, default=4)
    ap.add_argument("--out")
    a = ap.parse_args()
    if a.seed is not None:
        return one(a)
    todo, live, lines = seeds(a.seeds), {}, {}
    env = {**os.environ, "OMP_NUM_THREADS": "1", "OPENBLAS_NUM_THREADS": "1", "LP_NUM_THREADS": "1"}
    want = list(todo)
    import time
    while todo or live:
        while todo and len(live) < a.jobs:
            s = todo.pop(0)
            f = tempfile.TemporaryFile("w+")
            cmd = [sys.executable, __file__, "--body", a.body, "--seed", str(s), "--seconds", str(a.seconds), "--off", str(a.off)] + ["--wrist"] * a.wrist + ["--level"] * a.level
            live[s] = subprocess.Popen(cmd, stdout=f, env=env), f
        for s, (proc, f) in list(live.items()):
            if proc.poll() is not None:
                f.seek(0)
                rows = [x for x in f.read().splitlines() if x.startswith('{"seed"')]
                lines[s] = rows[-1] if rows else json.dumps({"seed": s, "crashed": proc.returncode})
                r = json.loads(lines[s])
                print({k: r.get(k) for k in ("seed", "held", "held_s", "tries", "falls", "target", "wall_s", "errors", "crashed")}, file=sys.stderr)
                del live[s]
        time.sleep(0.2)
    if a.out:
        Path(a.out).parent.mkdir(parents=True, exist_ok=True)
        Path(a.out).write_text("\n".join(lines[s] for s in want) + "\n")


if __name__ == "__main__":
    main()
