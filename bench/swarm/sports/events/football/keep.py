"""The goalkeeper: its senses, its training event (Train), and the referee's shots and shoot-outs."""
import mujoco
import numpy as np

from flight import aim, cross
from gait import BASE, HERE, KD, KP, Q0, Gait
from pitch import BALL_R, GOAL_H, GOAL_W, SPOT, Physics, Robot, build

TEE = BALL_R + 0.005                    # a shot starts clear of the turf: MuJoCo's sliding contact would pop it up
EXTRA, LINE = 15, SPOT - 0.12          # the keeper's pelvis stands this far out, facing the spot
READY = Q0.copy()

# what the extra outputs move as a whole, in the frame where the ball always comes to the keeper's left (radians per unit)
DIVE = np.zeros((7, 29))
for row, joints in enumerate(({1: 0.7, 7: 0.7},                      # both hips lean the body to the left
                              {6: 0.5, 9: -1.0, 10: 0.5},            # the right leg pushes off
                              {0: -0.5, 3: 1.0, 4: -0.5},            # the left leg folds
                              {16: 1.2}, {15: -1.2},                 # left arm out, left arm up
                              {22: -1.2}, {23: 1.0})):               # right arm up, right arm across
    for j, a in joints.items():
        DIVE[row, j] = a


class Goalie:
    """Observation and memory of the keeper. The world is mirrored so that every shot comes to its left."""

    def __init__(self, robot, physics, train=False):
        k = robot.k
        self.r, self.p = robot, physics
        self.g = Gait(robot, DIVE, idle=True)
        self.home, self.shot, self.since, self.when = np.zeros((k, 2)), np.zeros(k, bool), np.zeros(k), np.ones(k)
        self.at = np.zeros((k, 2))                                    # where the ball will cross (y, z), known once it is struck

    def reset(self, i, home):
        self.g.reset(i, 0.25)
        self.home[i], self.shot[i], self.since[i], self.when[i], self.at[i] = home, False, 0, 1.0, (0, 0.7)

    def see(self, i, at, when):
        """The shot is off: it will cross at (y, z) after `when` seconds. Facing the spot, the keeper's left is -y."""
        self.shot[i], self.since[i], self.at[i], self.when[i] = True, 0, at, when
        self.g.phase[i] = 0.75 if at[0] - self.r.pos[i, 1] > 0 else 0.25       # mirrored when it comes to the right

    def obs(self):
        r, p = self.r, self.p
        base = self.g.obs()
        side = np.where(self.g.flipped(), -1.0, 1.0)
        rel = np.clip(p.ball - r.pos, -8, 8)
        aim_y = np.where(self.shot, -(self.at[:, 0] - r.pos[:, 1]), 0) * side       # to the left of the pelvis, mirrored
        left = self.shot.astype(float)
        yaw = r.yaw()
        extra = [aim_y, np.where(self.shot, self.at[:, 1], 0), left * np.clip(self.when - self.since, -0.5, 1.5), left, np.minimum(self.since, 1),
                 -0.3 * rel[:, 0], -0.5 * side * rel[:, 1], rel[:, 2], -0.1 * p.ball_v[:, 0], -0.2 * side * p.ball_v[:, 1], 0.2 * p.ball_v[:, 2],
                 self.home[:, 0] - r.pos[:, 0], side * (r.pos[:, 1] - self.home[:, 1]), -side * np.sin(yaw), -np.cos(yaw)]
        return np.concatenate([base, np.stack(extra, 1)], 1)

    def watch(self):
        self.since = np.where(self.shot, self.since + 0.02, 0)
        self.g.tick(np.zeros((self.r.k, 3)))


def draw_shot(rng, speed=(6.0, 12.0)):
    """A shot on target: uniform over the goal mouth. Returns launch velocity, where it crosses, and when."""
    while True:
        y, z = rng.uniform(-1, 1) * (GOAL_W / 2 - BALL_R), rng.uniform(BALL_R, GOAL_H - BALL_R)
        v = aim(y, z, rng.uniform(*speed))
        at = cross([[0, 0, TEE]], [v], SPOT, h=0.01, until=2.5)[0]
        if np.isfinite(at).all() and abs(at[0]) < GOAL_W / 2 - BALL_R and at[1] < GOAL_H - BALL_R:
            return v, at[:2], at[2]


class Train:
    HIDDEN, FREEZE_NORM = (512, 256, 128), True
    HORIZON, WAIT, AFTER = 150, (12, 40), 18
    SPEED, SAVE = (6.0, 12.0), 25.0

    def __init__(self, count=1, seed=0):
        self.k, self.rng = count, np.random.default_rng(seed)
        self.m = build(robots=(("", (0, 0, 0), 0.0),), fast=True, tumble=True)
        self.d = [mujoco.MjData(self.m) for _ in range(count)]
        self.r = Robot(self.m, self.d)
        self.p = Physics(self.m, self.d, [self.r], KP, KD)
        self.s = Goalie(self.r, self.p)
        self.nobs, self.nact, self.t = BASE + EXTRA, 30 + len(DIVE), np.zeros(count, int)
        self.go, self.v, self.plan = np.zeros(count, int), np.zeros((count, 3)), np.zeros((count, 3))
        self.done, self.saved, self.near, self.hit = np.zeros(count, bool), np.zeros(count, bool), np.full(count, 9.0), np.zeros(count, bool)
        b = lambda n: self.m.body(n).id
        self.parts = [b(f"{s}_{j}") for s in ("left", "right") for j in ("wrist_yaw_link", "elbow_link", "knee_link", "ankle_roll_link")] + [b("torso_link"), b("pelvis")]
        self.where = np.zeros((count, len(self.parts), 3))
        for i in range(count):
            self.reset(i)

    def reset(self, i):
        d = self.d[i]
        mujoco.mj_resetData(self.m, d)
        self.r.put(i, d, (LINE + self.rng.normal(0, 0.03), self.rng.normal(0, 0.05), 0.765), np.pi + self.rng.normal(0, 0.05), READY + self.rng.normal(0, 0.03, 29))
        d.qpos[self.p.bq:self.p.bq + 3] = 0, 0, BALL_R
        mujoco.mj_forward(self.m, d)
        self.r.read_one(i, d)
        self.where[i] = d.xpos[self.parts]
        self.p.ball[i], self.p.ball_v[i], self.p.touch[i] = (0, 0, BALL_R), 0, 0
        self.s.reset(i, (LINE, 0))
        self.v[i], at, when = draw_shot(self.rng, self.SPEED)
        self.plan[i] = *at, when
        self.t[i], self.go[i] = 0, self.rng.integers(*self.WAIT)
        self.done[i], self.saved[i], self.near[i], self.hit[i] = False, False, 9.0, False

    def obs(self):
        return self.s.obs().astype(np.float32)

    def step(self, act):
        self.p.advance(self.s.g.targets(act.astype(float)))
        self.t += 1
        self.r.read(); self.p.read()
        for i, d in enumerate(self.d):
            self.where[i] = d.xpos[self.parts]
            if self.t[i] == self.go[i]:
                d.qpos[self.p.bq + 2] = TEE
                d.qvel[self.p.bv:self.p.bv + 3] = self.p.ball_v[i] = self.v[i]
                self.s.see(i, self.plan[i, :2], self.plan[i, 2])
        self.s.watch()

    def reward(self):
        r, s, p = self.r, self.s, self.p
        left = s.when - s.since
        self.hit |= s.shot & ((p.touch & 3) > 0)
        # distance from the nearest part of the body to where the ball will cross, on the goal plane
        gap = np.hypot(self.where[:, :, 1] - s.at[:, None, 0], self.where[:, :, 2] - s.at[:, None, 1]).min(1)
        live = s.shot & (left > -0.02) & ~self.hit
        self.near = np.where(live, gap, self.near)
        over = s.shot & ~self.done & (left < -0.12)
        goal = p.ball[:, 0] > SPOT
        self.saved = np.where(over, ~goal, self.saved)
        self.done |= over
        urge = np.exp(-np.maximum(left, 0) / 0.35)
        still = np.exp(-((r.q - READY) ** 2).sum(1) / 3) * np.clip(r.R[:, 2, 2], 0, 1)
        cost = 0.01 * ((s.g.act - s.g.was) ** 2).mean(1) + 0.002 * (r.w ** 2).sum(1)
        rew = 0.3 * still * ~s.shot + live * urge * (np.exp(-gap / 0.5) + np.exp(-(gap / 0.15) ** 2)) + self.hit * ~self.done * 1.0 \
            + over * self.SAVE * np.where(goal, 0.0, 1.0) - np.minimum(cost, 1)
        early = ~s.shot & ((r.pos[:, 2] < 0.5) | (r.R[:, 2, 2] < 0.6))
        dead = early | (self.done & (left < -0.12 - 0.02 * self.AFTER))
        return rew - 3.0 * early, dead, {"official": over * self.saved.astype(float), "saved": self.saved.astype(float), "near": np.minimum(self.near, 9),
                                         "hit": self.hit.astype(float), "early": early.astype(float), "wide": np.abs(s.at[:, 0]), "fell": (r.pos[:, 2] < 0.45).astype(float)}


class Keeper:
    """The keeper in the judge's world: a stance until the shot, then one committed save, each with its bet."""

    def __init__(self, robot, physics, home=(LINE, 0.0), net="keep.npz"):
        from ppo import Policy
        self.s, self.p, self.r, self.pi = Goalie(robot, physics), physics, robot, Policy(HERE / net)
        self.s.reset(0, home)
        self.t, self.hit, self.over = 0, False, False

    def facts(self):
        s, left = self.s, self.s.when[0] - self.s.since[0]
        near = "none" if not s.shot[0] else "body" if abs(s.at[0, 0] - s.home[0, 1]) < 0.45 else "dive"
        return {"shot": bool(s.shot[0]), "zone": near, "up": bool(self.r.pos[0, 2] > 0.55), "touched": self.hit,
                "over": bool(s.shot[0] and left < -0.15), "saved": bool(s.shot[0] and left < -0.15 and self.p.ball[0, 0] < SPOT + BALL_R)}

    def propose(self, f):
        if f["over"]:
            return None
        if not f["shot"]:
            return {"ready": {"act": "net", "expect": {"shot": True, "up": True}, "within": 200, "want": 1}}
        return {f"{f['zone']}": {"act": "net", "expect": {"over": True, "saved": True, "touched": True}, "within": 150, "want": 1}}

    def act(self, command):
        return self.s.g.targets(self.pi(self.s.obs().astype(np.float32)))

    def after(self, shift=0):
        self.t += 1
        self.hit |= bool(self.s.shot[0] and (int(self.p.touch[0]) >> shift) & 3)
        self.s.watch()


class Statue(Keeper):
    """Baseline: the running policy standing on the line."""

    def __init__(self, robot, physics, home=(LINE, 0.0)):
        import g1
        super().__init__(robot, physics, home, net=g1.HERE / "g1_run.npz")

    def act(self, command):
        return self.s.g.targets(self.pi(self.s.obs()[:, :BASE].astype(np.float32)))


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
    body = (Keeper if kind == "keeper" else Statue)(r, p, (r.pos[0, 0], 0.0))
    v, at, when = draw_shot(rng)
    go, loop, rows, wakes, act = int(rng.integers(25, 60)), Loop(), [], [], None
    loop.score.update({k: list(x) for k, x in score.items()})
    film, crossed, prev, touched_at, low, reach = Film("one") if video else None, None, p.ball[0].copy(), None, False, 9.0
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
            body.s.see(0, at, when)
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
            if striker.launch is not None and not keeper.s.shot[0]:
                at = cross(p.ball, p.ball_v, SPOT, h=0.01)[0]
                if np.isfinite(at).all():
                    keeper.s.see(0, at[:2], at[2])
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
