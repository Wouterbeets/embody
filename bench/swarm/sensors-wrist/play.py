"""Play seeds in the plain kitchen and measure how well the hand is aimed.

    python play.py --body DIR --seeds 0-15 --out runs/dev-blind.jsonl [--wrist] [--jobs 4]

One line per seed: the receipt, every event, and per attempt where the hand believed the object stood against where it stood.
The truth is read from the simulator for the record only; the body never sees it.
With --wrist the camera of the working hand is drawn only while the body wants a picture (`wrist_wants`), because drawing costs more than the
physics. Pictures nobody looks at change nothing: they touch neither the physics nor another sense's noise.
With --off D the head camera sees every loose object D m beside where it stands, in a direction drawn from the seed: a head camera knocked out
of line, or a thing moved since it was last looked at.
With --joint S every arm joint's encoder is off by an angle of its own for the whole trial, normal with S degrees, at most 1.5 degrees: the
body's idea of where its hand is no longer holds. The aim is then measured from where the hand really is.
With --askew S each wrist camera sits crooked for the whole trial and the body does not know: turned about each of its axes by a normal angle
of S degrees and moved along each by 5 mm times S, both cut at twice their spread.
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
        m, self.of_hand = world.m, {}
        for i, b in enumerate(world.hands):
            for g in range(m.ngeom):
                k = m.geom_bodyid[g]
                while k and k != b:
                    k = m.body_parentid[k]
                if k == b:
                    self.of_hand[g] = i

    def places(self):
        return [self.w.d.xpos[b].copy() for b in self.w.things]

    def slip(self, task):
        """Where the hand is minus where the body believes it is, in the counter's axes: not zero once the encoders are off."""
        off = getattr(self.w, "encoder_off", None)
        if off is None:
            return 0.0, 0.0
        from robot_core import Kin
        d, w, tip = self.w.d, self.w, task.servo.side + "_tip"
        q, quat, pos = d.qpos[w.qa], d.qpos[w.bq + 3:w.bq + 7].tolist(), d.qpos[w.bq:w.bq + 3].tolist()
        is_, thought = (Kin(v.tolist(), quat, pos).point(tip) for v in (q, q + off))
        f = task.servo.frame
        a, b = f.into(is_), f.into(thought)
        return a[0] - b[0], a[1] - b[1]

    def aim(self, task):
        (x, y), (u, v) = self.believed(task), self.slip(task)
        return [round(x + u, 4), round(y + v, 4)]

    def hand(self, task):
        s, (u, v) = task.servo, self.slip(task)
        x, y, _ = s.frame.into(tuple(self.places()[self.now["thing"]]))
        return [round(s.meas[0] + u - x, 4), round(s.meas[1] + v - y, 4)]

    def believed(self, task):
        f, o = task.servo.frame, task.servo.offset
        x, y, _ = f.into(tuple(self.places()[self.now["thing"]]))
        seen = getattr(task.ctx.wrist, "believes", None)
        if seen:                            # the wrist camera's word for it; the servo's frame then also holds the clearance beside the thing
            u, v, _ = f.into((*seen, f.z))
            return u - x, v - y
        return o[0] - x, o[1] - y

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
            n["hand_from_object"] = self.hand(task)
        if n["contact"] is None:
            for i in range(w.d.ncon):
                c = w.d.contact[i]
                for a, b in ((c.geom1, c.geom2), (c.geom2, c.geom1)):
                    if a in self.of_hand and w.m.geom_bodyid[b] in w.things and w.m.geom_bodyid[b] == w.things[n["thing"]]:
                        verb = next((v for v in ("park", "probe", "to", "arc", "by", "hold") if v in s.seg), "?")
                        n["contact"] = {"tick": w.tick, "step": s.i, "verb": verb, "aim": self.aim(task),
                                        "hand": self.hand(task)}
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


def unzero(world, seed, sd, fingers=0.0):
    """Every encoder of both arms, and of the fingers if asked, gets a zero of its own. It stands between the joint and everything outside it: what the body reads, and what
    the motor holds when it is told an angle."""
    import numpy as np
    off = np.zeros(43)
    off[15:29] = np.clip(np.random.default_rng([seed, 61]).normal(0, sd, 14), -1.5, 1.5) * math.pi / 180
    off[29:] = np.clip(np.random.default_rng([seed, 62]).normal(0, fingers, 14), -1.5, 1.5) * math.pi / 180
    world.encoder_off, step = off, world.step

    def through(act=None):
        if act and act.get("q") is not None:
            act = {**act, "q": np.asarray(act["q"], float) - off}
        state = step(act)
        state["motors"]["q"] = [round(float(v), 4) for v in world.d.qpos[world.qa] + off]
        state["applied"]["q"] = (world.cmd["q"] + off).tolist()
        return state
    world.step = through


def crooked(world, seed, sd):
    """Turns and shifts both wrist cameras in their brackets. Only the camera that takes the pictures moves, not the one the body believes in."""
    import mujoco
    import numpy as np
    r, cam, out = np.random.default_rng([seed, 71]), world.rig.wrist, {}
    for side in "lr":
        turn, move = (np.clip(r.normal(0, 1, 3), -2, 2) * k for k in (sd * math.pi / 180, 0.005 * sd))
        q, D = np.zeros(4), np.zeros(9)
        angle = np.linalg.norm(turn)
        mujoco.mju_axisAngle2Quat(q, turn / max(angle, 1e-9), angle)
        mujoco.mju_quat2Mat(D, q)
        R, p = cam.pose[side]
        cam.pose[side] = R @ D.reshape(3, 3), p + R @ move
        out[side] = {"deg": round(math.degrees(angle), 2), "mm": round(1000 * float(np.linalg.norm(move)), 1)}
    return out


def one(a):
    from g1_senses import SenseCfg
    from plain_kitchen import PlainKitchen, Player
    out = tempfile.mkdtemp(dir="/dev/shm") if a.wrist else None
    w = PlainKitchen(a.seed, ("tactile",) * a.touch + ("wrist",) * a.wrist, out_dir=out, cfg=SenseCfg())
    p = Player(w, a.body, a.seed)
    task = p.body.ctx.modules["task"]
    look = Watch(w)
    if a.off:
        misplace(w, p.body.ctx.modules["eye"].net, a.seed, a.off)
    if a.joint or a.fingers:
        unzero(w, a.seed, a.joint, a.fingers)
    askew = crooked(w, a.seed, a.askew) if a.askew and a.wrist else None
    if a.wrist:
        w.m.vis.map.znear = 0.01 / w.m.stat.extent      # else nothing nearer than 1 % of the room's size, 8 to 9 cm, is drawn and the hand looks cut open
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
    line = {"seed": a.seed, "wrist": a.wrist, "touch": a.touch, "off": a.off, "joint": a.joint, "fingers": a.fingers, "askew": askew, **out_, "attempts": look.tries, "events": [[t, k, v] for t, k, v in p.log]}
    print(json.dumps(line, default=float))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--body", required=True)
    ap.add_argument("--seeds", default="0")
    ap.add_argument("--seed", type=int)
    ap.add_argument("--wrist", action="store_true")
    ap.add_argument("--touch", action="store_true", help="hand cells too, for a body with the grasp of sensors-hands")
    ap.add_argument("--off", type=float, default=0.0)
    ap.add_argument("--joint", type=float, default=0.0, help="spread of the arm encoders' zero errors, degrees")
    ap.add_argument("--fingers", type=float, default=0.0, help="the same for the finger encoders")
    ap.add_argument("--askew", type=float, default=0.0, help="spread of the wrist cameras' mounting error, degrees and 5 mm")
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
            cmd = [sys.executable, __file__, "--body", a.body, "--seed", str(s), "--seconds", str(a.seconds), "--off", str(a.off), "--joint", str(a.joint), "--askew", str(a.askew), "--fingers", str(a.fingers)] + ["--wrist"] * a.wrist + ["--touch"] * a.touch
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
