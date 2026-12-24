"""The goalkeeper: stands, sees the shot, rehearses the nearest dives of the library against it and does the best one.
Also the referee's shots (play_shot) and shoot-outs (play_duel)."""
import os

import mujoco
import numpy as np

import pitch  # noqa: F401  puts the kit on the path
import g1
from dive import HERE, LINE, TEE, Diver, poses, turned
from flight import aim, cross
from gait import KD, KP, Q0, Gait
from pitch import BALL_R, GOAL_H, GOAL_W, SPOT, Physics, Robot, build
from ppo import Policy


def draw_shot(rng, speed=(6.0, 12.0)):
    """A shot on target: uniform over the goal mouth. Returns launch velocity, where it crosses, and when."""
    while True:
        y, z = rng.uniform(-1, 1) * (GOAL_W / 2 - BALL_R), rng.uniform(BALL_R, GOAL_H - BALL_R)
        v = aim(y, z, rng.uniform(*speed))
        at = cross([[0, 0, TEE]], [v], SPOT, h=0.01, until=2.5)[0]
        if np.isfinite(at).all() and abs(at[0]) < GOAL_W / 2 - BALL_R and at[1] < GOAL_H - BALL_R:
            return v, at[:2], at[2]


class Statue:
    """Baseline: the running policy standing on the line."""

    dives = False

    def __init__(self, robot, physics):
        self.r, self.p, self.g, self.pi = robot, physics, Gait(robot), Policy(g1.HERE / "g1_run.npz")
        self.g.reset(0, 0.25)
        self.g.tick(np.zeros((1, 3)))
        self.t, self.shot, self.hit, self.at, self.when = 0, None, False, None, 0.0

    def see(self, at, when):
        """The shot is off and will cross at (y, z) after `when` seconds."""
        self.shot, self.at, self.when = self.t, at, when

    def since(self):
        return 0.02 * (self.t - self.shot) if self.shot is not None else -1.0

    def facts(self):
        shot, reach = self.shot is not None, abs(self.at[0] - self.r.pos[0, 1]) if self.at is not None else 0
        over = shot and self.since() > self.when + 0.15
        if shot and not hasattr(self, "zone"):
            self.zone = "body" if reach < 0.45 else "side" if reach < 1.4 else "corner"
        return {"shot": shot, "zone": getattr(self, "zone", "none"), "up": bool(self.r.pos[0, 2] > 0.55), "touched": self.hit, "over": bool(over),
                "saved": bool(over and self.p.ball[0, 0] < SPOT + BALL_R)}

    def propose(self, f):
        if f["over"]:
            return None
        if not f["shot"]:
            return {"ready": {"act": "stand", "expect": {"shot": True, "up": True}, "within": 200, "want": 1}}
        return {f["zone"]: {"act": "save", "expect": {"over": True, "saved": True, "touched": True}, "within": 150, "want": 1,
                            "until": {"over": True}}}

    def act(self, command):
        return self.g.targets(self.pi(self.g.obs().astype(np.float32)))

    def after(self, shift=0):
        self.t += 1
        self.hit |= bool(self.shot is not None and (int(self.p.touch[0]) >> shift) & 3)
        self.g.tick(self.command())

    def command(self):
        return np.zeros((1, 3))


class Keeper(Statue):
    """Side-steps towards the ball while there is time, then dives, rehearsing again and again on the way down."""

    LIBRARY, LEAD, AGAIN, LAST = None, 0.95, 0.1, 0.12        # s before the ball: go down; between rehearsals; too late to rehearse

    def __init__(self, robot, physics):
        super().__init__(robot, physics)
        self.dive, self.asked, self.promise = None, 0, None
        if Keeper.LIBRARY is None:
            z = np.load(HERE / "dives.npz")
            Keeper.LIBRARY = {k: z[k] for k in z.files}

    def command(self):
        if self.shot is None or self.dive is not None:
            return np.zeros((1, 3))
        yaw = self.r.yaw()[0]
        left = -(self.at[0] - self.r.pos[0, 1])
        side = np.clip(1.5 * left, -0.5, 0.5) if abs(left) > 0.1 else 0.0
        return np.array([[0.0, side, np.clip(2 * np.sin(np.pi - yaw), -0.5, 0.5)]])

    def rehearse(self):
        w = MODELS.setdefault("diver" + self.r.prefix, Diver(64))
        w.load(self.p.m, self.p.d[0], self.r.prefix)
        lib, left, reach = self.LIBRARY, self.when - self.since(), self.at[0] - self.r.pos[0, 1]
        if self.dive is None:
            self.right, self.down = bool(reach > 0), self.since()
            far = (((lib["at"] - [abs(reach), self.at[1], left]) / [0.35, 0.45, 0.12]) ** 2).sum(1)
            x0, rounds, width = lib["dive"][np.argsort(far)[:8]].astype(float), 4, 0.5
            if PLAIN:
                self.dive, self.asked = x0[0], np.inf
                return
        else:
            x0, rounds, width = self.dive[None], 2, 0.3
        now = self.since() - self.down
        self.promise, self.dive, _ = w.search(x0, self.right, now, now + left + 0.15, rounds, width)
        self.asked = self.since()

    def act(self, command):
        if self.shot is None or (self.dive is None and self.when - self.since() > self.LEAD):
            return super().act(command)
        if self.dive is None or (self.since() - self.asked >= self.AGAIN - 1e-6 and self.when - self.since() > self.LAST):
            self.rehearse()
        return np.clip(turned(poses(self.dive[None], self.since() - self.down + 0.02), self.right), self.r.lo, self.r.hi)


PLAIN = bool(os.environ.get("PLAIN"))                                  # play.py --plain


# ---- referee ------------------------------------------------------------------------------------------------------------------
MODELS = {}


def play_shot(job):
    """One shot of event 3. seed, n, kind (keeper, stand or empty), score, video."""
    seed, n, kind, score, video = job
    from embody import Loop
    from play import Film
    m = MODELS.setdefault("one", build(robots=(("", (0, 0, 0), 0.0),)))
    d = mujoco.MjData(m)
    r = Robot(m, [d])
    p = Physics(m, [d], [r], KP, KD)
    rng = np.random.default_rng([seed, n, 3])
    r.put(0, d, (LINE if kind != "empty" else SPOT + 40, 0, 0.765), np.pi, Q0)
    d.qpos[p.bq:p.bq + 3] = 0, 0, BALL_R
    mujoco.mj_forward(m, d)
    r.read(); p.read()
    body = (Keeper if kind == "keeper" else Statue)(r, p)
    v, at, when = draw_shot(rng)
    go, loop, rows, wakes, act = int(rng.integers(25, 60)), Loop(), [], [], None
    loop.score.update({k: list(x) for k, x in score.items()})
    film, crossed, prev, touched_at, low = Film("one") if video else None, None, p.ball[0].copy(), None, False
    for t in range(1, go + round(when / 0.02) + 75):
        f = body.facts()
        tick = loop.tick(f, body.propose)
        if tick["result"]:
            rows.append(tick["result"])
        if tick["wake"] == "miss":
            wakes.append({"seed": seed, "shot": n, "t": t, "bet": tick["result"], "facts": f, "at": at.tolist(), "speed": float(np.linalg.norm(v))})
        act = tick["bet"]["act"] if tick["bet"] else act
        p.advance(body.act(act))
        r.read(); p.read()
        if t == go:
            d.qpos[p.bq + 2], d.qvel[p.bv:p.bv + 3] = TEE, v
            p.read()
            body.see(at, when)
        body.after()
        if touched_at is None and t > go and body.hit:
            touched_at = t
            low = bool(r.pos[0, 2] < 0.45)
        b = p.ball[0]
        if crossed is None and prev[0] < SPOT + BALL_R <= b[0] and abs(b[1]) < GOAL_W / 2 and b[2] < GOAL_H:
            crossed = t
        prev = b.copy()
        if film and t % 2 == 0:
            film.shoot(d, [SPOT - 1.2, 0, 0.7], distance=5.2, azimuth=25, elevation=-10)
    if film:
        film.save(video)
    res = {"seed": seed, "shot": n, "speed": round(float(np.linalg.norm(v)), 2), "at": np.round(at, 2).tolist(), "time": round(float(when), 2),
           "saved": crossed is None, "touched": touched_at is not None, "down_at_touch": low, "down_at_end": bool(r.pos[0, 2] < 0.45),
           "bets_kept": sum(x["kept"] for x in rows), "bets_missed": sum(not x["kept"] for x in rows)}
    return res, rows, wakes


def play_duel(job):
    """One seed of the shoot-out: five kicks, striker against keeper in one world. The striker's loop bets on a corner before each
    kick and keeps its record through the five. (All kicks of a seed run in one job; the other jobs of the seed return nothing.)"""
    seed, n, _, score, video = job
    if n:
        return None
    from body import Kicker
    from embody import Loop
    from play import CORNERS, Film
    m = MODELS.setdefault("two", build(robots=(("", (0, 0, 0), 0.0), ("k_", (0, 0, 0), 0.0))))
    loop, out, rows, wakes = Loop(), [], [], []
    loop.score.update({k: list(x) for k, x in score.items()})
    film = Film("two") if video else None
    names = ["left low", "left high", "right low", "right high"]
    for n in range(5):
        d = mujoco.MjData(m)
        a, b = Robot(m, [d]), Robot(m, [d], "k_")
        p = Physics(m, [d], [a, b], KP, KD)
        rng = np.random.default_rng([seed, n, 4])
        back, side, turn = rng.uniform(1.2, 3.2), rng.uniform(-0.5, 0.5), rng.uniform(-0.3, 0.3)
        a.put(0, d, (-back, side, 0.765), turn, Q0 + rng.normal(0, 0.02, 29))
        b.put(0, d, (LINE, 0, 0.765), np.pi, Q0)
        d.qpos[p.bq:p.bq + 3] = 0, 0, BALL_R
        mujoco.mj_forward(m, d)
        a.read(); b.read(); p.read()
        bet = loop.tick({"kick": n, "goal": None}, lambda f: {f"corner {c}": {"act": k, "expect": {"goal": True}, "within": 1, "want": 1 + 1e-6 * rng.random() - 1e-6}
                                                               for k, c in enumerate(names)})["bet"]
        striker, keeper = Kicker(a, p, CORNERS[bet["act"]]), Keeper(b, p)
        own, plan, goal, prev = Loop(), None, False, p.ball[0].copy()
        for t in range(500):
            tick = own.tick(striker.facts(), striker.propose)
            plan = tick["bet"]["act"] if tick["bet"] else plan
            p.advance(striker.act(plan), keeper.act("net"))
            a.read(); b.read(); p.read()
            striker.after()
            if striker.launch is not None and keeper.shot is None:
                at = cross(p.ball, p.ball_v, SPOT, h=0.01)[0]
                if np.isfinite(at).all():
                    keeper.see(at[:2], at[2])
            keeper.after(shift=3)
            ball = p.ball[0]
            goal |= bool(prev[0] < SPOT + BALL_R <= ball[0] and abs(ball[1]) < GOAL_W / 2 and ball[2] < GOAL_H and striker.touches == 1)
            prev = ball.copy()
            if film and t % 2 == 0:
                film.shoot(d, [SPOT * 0.55, 0, 0.6], distance=8.5, azimuth=35, elevation=-14)
            if striker.s.t0[0] >= 0 and t > striker.s.t0[0] + 130:
                break
        result = loop.tick({"kick": n, "goal": goal}, lambda f: None)["result"]
        rows.append(result)
        speed = float(np.linalg.norm(striker.launch)) if striker.launch is not None else 0.0
        out.append({"seed": seed, "kick": n, "corner": names[bet["act"]], "speed": round(speed, 2), "goal": goal, "saved": bool(keeper.hit and not goal),
                    "bets_kept": int(result["kept"]), "bets_missed": int(not result["kept"])})
        if not result["kept"]:
            wakes.append({"seed": seed, "kick": n, "bet": result, "touched": keeper.hit, "speed": speed})
    if film:
        film.save(video)
    return out, rows, wakes


def summary(event, res):
    k = len(res)
    if event == "shootout":
        return {"event": event, "kicks": k, "goals": sum(r["goal"] for r in res), "saved": sum(r["saved"] for r in res),
                "missed": sum(not r["goal"] and not r["saved"] for r in res), "bets_kept": sum(r["bets_kept"] for r in res), "bets_missed": sum(r["bets_missed"] for r in res)}
    out = {"event": event, "shots": k, "saved": sum(r["saved"] for r in res), "bets_kept": sum(r["bets_kept"] for r in res),
           "bets_missed": sum(r["bets_missed"] for r in res)}
    for name, lo, hi in (("centre", 0, 0.6), ("side", 0.6, 1.5), ("corner", 1.5, 9)):
        part = [r["saved"] for r in res if lo <= abs(r["at"][0]) < hi]
        out[name] = f"{sum(part)}/{len(part)}"
    for name, lo, hi in (("slow_6_8", 0, 8), ("mid_8_10", 8, 10), ("fast_10_12", 10, 99)):
        part = [r["saved"] for r in res if lo <= r["speed"] < hi]
        out[name] = f"{sum(part)}/{len(part)}"
    out["down_at_end"] = sum(r["down_at_end"] for r in res)
    return out
