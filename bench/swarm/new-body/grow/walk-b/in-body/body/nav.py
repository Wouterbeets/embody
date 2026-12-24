"""Who has the legs, and where they go: recover, walk to a numbered goal, stand. Plus the map of what is in the way.

A goal never changes. Any change, a pure turn included, is a new goal with a new number, and it starts with nothing carried over.
Bets expect the fact `nav_done` to equal that number.
"""
import heapq
import math
from collections import deque
from dataclasses import dataclass

import numpy as np

import robot_core as core
from motor import TIER
from reach import FLAT, TUCK, Arms, arm_pose
from stance import Stance

CYCLE = 345                      # ticks of one gait cycle; a walk part may say otherwise with `cycle`
FAR, NEAR = 0.7, 0.35            # m/s
UP_TICKS, UP_MARGIN = 100, -0.40  # 0.2 s of unbroken calm, whatever the margin: the grown getup part holds a stand that long
CALM = 0.35                      # m/s of the centre of mass at which planted feet can take over from stepping ones
MAX_TURN, STALL, PRESS, SETTLE = 0.9, 2000, 600, 100
FINE, AHEAD, PATIENT = 0.5, 0.01, 1500          # metres from the goal where the precise walk takes over; soles ahead of the pelvis when planted; ticks it may take without headway


@dataclass(frozen=True)
class Goal:
    rev: int
    x: float
    y: float
    yaw: float
    tol: float = 0.03
    tol_yaw: float = 0.06
    give: float = 0.0            # how far it may give way sideways when something beside the goal stops the body
    only_heading: bool = False   # a look: the place may be off by 30 cm once the heading is right


class Map:
    """5 cm cells in the world frame, three layers by height: 0 ankle (8-50 cm), 1 waist (50-100), 2 chest (100-150).
    Unknown is free. Lidar fills it; without lidar the eight range rays do, and stuck walks mark the ankle layer."""
    CELL, N, EDGES = 0.05, 200, (0.08, 0.50, 1.00, 1.50)

    def __init__(self):
        self.o, self.hit = None, np.zeros((3, self.N, self.N), np.float32)
        self.floor = np.zeros((self.N, self.N), np.float32)

    def _index(self, xy):
        i = np.floor((np.asarray(xy) - self.o) / self.CELL).astype(int)
        return i, ((i >= 0) & (i < self.N)).all(-1)

    def center(self, xy):
        if self.o is None:
            self.o = np.asarray(xy[:2], float) - self.CELL * self.N / 2

    def points(self, P, near, reach=0.45):
        """World points of one lidar frame. Those within `reach` of the body's own axis are its arms."""
        P = P[np.hypot(P[:, 0] - near[0], P[:, 1] - near[1]) > reach]
        idx, ok = self._index(P[:, :2])
        idx, z = idx[ok], P[ok, 2]
        self.hit *= 0.98
        for k in range(3):
            m = (z > self.EDGES[k]) & (z <= self.EDGES[k + 1])
            np.add.at(self.hit[k], (idx[m, 0], idx[m, 1]), 1.0)
        np.minimum(self.hit, 12.0, out=self.hit)
        m = np.abs(z) < 0.05
        self.floor[idx[m, 0], idx[m, 1]] = 1.0
        self.hit[0][idx[m, 0], idx[m, 1]] *= 0.7              # the floor shows there: nothing low stands on it

    def ring(self, s, rays):
        for k, r in enumerate(rays):
            if r < 2.9 and (k % 8 < 8):
                a = k * math.pi / 4
                self.mark((s.pos[0] + r * math.cos(a), s.pos[1] + r * math.sin(a)), 1, 1.0)

    def mark(self, xy, layer, amount=6.0):
        i, ok = self._index(np.asarray(xy, float))
        if ok:
            self.hit[layer, i[0], i[1]] = min(12.0, self.hit[layer, i[0], i[1]] + amount)

    def tread(self, xy):
        """A loaded foot proves free floor."""
        i, ok = self._index(np.asarray(xy, float))
        if ok:
            self.hit[0, max(0, i[0] - 1):i[0] + 2, max(0, i[1] - 1):i[1] + 2] = 0.0

    def solid(self):
        return (self.hit > 2.5).any(0)

    def cost(self):
        """Dear, not forbidden, so the body can always back out: 10 cm cells, body half width 24 cm."""
        s = self.solid()
        n = self.N // 2
        s = s.reshape(n, 2, n, 2).any((1, 3))
        c = np.ones((n, n), np.float32)
        for r, price in ((3, 4.0), (2, 15.0), (1, 25.0)):
            pad, near = np.pad(s, r), np.zeros_like(s)
            for i in range(-r, r + 1):
                for j in range(-r, r + 1):
                    if i * i + j * j <= r * r + 1:
                        near |= pad[r + i:r + i + n, r + j:r + j + n]
            c[near] = np.maximum(c[near], price)
        return c

    def clear_line(self, a, b, half=0.24, ends=0.3):
        """Nothing solid beside the straight way from a to b, first and last 30 cm aside."""
        a, b = np.asarray(a, float), np.asarray(b, float)
        d = np.linalg.norm(b - a)
        if d < 2 * ends:
            return True
        u = (b - a) / d
        t = np.arange(ends, d - ends, 0.05)[:, None, None]
        side = np.linspace(-half, half, 9)[None, :, None]
        P = (a + t * u + side * np.array([-u[1], u[0]])).reshape(-1, 2)
        i, ok = self._index(P)
        return not self.solid()[i[ok, 0], i[ok, 1]].any()


class Route:
    """A* on the 10 cm map, a few cells per tick."""

    def __init__(self, room, a, b):
        self.c, self.o, self.n = room.cost(), room.o, room.N // 2
        f = lambda p: tuple(int(min(self.n - 1, max(0, (p[k] - self.o[k]) / 0.1))) for k in (0, 1))
        self.a, self.b, self.end = f(a), f(b), b
        self.heap, self.g, self.came, self.path = [(0.0, self.a)], {self.a: 0.0}, {}, None

    def work(self, cells=40):
        for _ in range(cells):
            if not self.heap or self.path is not None:
                break
            _, u = heapq.heappop(self.heap)
            if u == self.b:
                out = [u]
                while u in self.came:
                    u = self.came[u]
                    out.append(u)
                self.path = [(self.o[0] + 0.1 * i + 0.05, self.o[1] + 0.1 * j + 0.05) for i, j in out[::-1]][1:-1] + [self.end]
                break
            for dx, dy, w in ((1, 0, 1), (-1, 0, 1), (0, 1, 1), (0, -1, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)):
                v = (u[0] + dx, u[1] + dy)
                if 0 <= v[0] < self.n and 0 <= v[1] < self.n:
                    g = self.g[u] + w * float(self.c[v])
                    if g < self.g.get(v, 1e9):
                        self.g[v], self.came[v] = g, u
                        heapq.heappush(self.heap, (g + math.hypot(v[0] - self.b[0], v[1] - self.b[1]), v))
        return self.path


class Room:
    """Feeds the map. A part called `room` replaces it if it offers the same `map`."""

    def __init__(self):
        self.scene()

    def scene(self):
        self.map, self.poses, self.seq, self.points = Map(), deque(maxlen=160), None, None

    def observe(self, ctx):
        s = ctx.s
        self.map.center(s.pos)
        T = s.pose.R[core.TORSO]
        R = core.mul(core.mul(s.R, T), core.LIDAR_R)
        self.poses.append((s.tick, R, s.world(s.pose.point(core.TORSO, core.LIDAR_P)), s.pos[:2], s.standing))
        self.points = None
        note = ctx.state.get("senses", {}).get("lidar")
        if note and note["seq"] != self.seq:
            self.seq = note["seq"]
            raw = read_cloud(note, ctx)
            if raw is not None:
                self._cloud(raw, note["tick"])
        elif not note and s.standing and s.tick % 50 == 0:
            self.map.ring(s, ctx.state.get("spatial", {}).get("clearance_8", ()))
        if s.standing and s.tick % 25 == 0:
            for i in (0, 1):
                if s.fn[i] > 150:
                    self.map.tread(s.feet[i][:2])

    def _cloud(self, raw, tick):
        """Each point with the pose of its own moment: a frame is swept over 100 ms."""
        by_tick = {p[0]: p for p in self.poses}
        taken = tick - np.round(raw[:, 3] / 2.0).astype(int)
        out, at = [], None
        for t in np.unique(taken):
            p = by_tick.get(int(t))
            if p is None or not p[4]:
                continue
            q, at = raw[taken == t, :3].astype(float), p
            out.append(q @ np.array(p[1]).reshape(3, 3).T + np.array(p[2]))
        if out:
            self.points = np.concatenate(out)
            self.map.points(self.points, at[3])


def read_cloud(note, ctx):
    if "points" in note:                                    # in-process benches may hand the array over
        return note["points"]
    if "path" not in note:
        return None
    from senses_io import read_frame
    f = read_frame(note["path"])
    return None if f is None or f[1] != note["tick"] else np.frombuffer(f[4], np.float32).reshape(f[2], f[3])


class Recover:
    """Owns the body from the fall until 0.2 s of unbroken calm. The getup part does the work."""

    def __init__(self, ctx):
        self.part, self.need, self.calm, self.last = ctx.parts.get("getup"), True, 0, None

    def scene(self):
        self.need, self.calm = True, 0

    def facts(self, ctx):
        return {"up": not self.need}

    def observe(self, ctx):
        s = ctx.s
        self.calm = self.calm + 1 if s.calm and s.margin > UP_MARGIN else 0
        self.need = s.down or (self.need and self.calm < UP_TICKS)

    def propose(self, ctx):
        if not self.need or self.part is None:
            return []
        return [{"id": "recover.getup", "tier": TIER["recover"], "want": 1.0, "expect": {"up": True}, "within": 5000, "act": self.act}]

    def act(self, ctx):
        if (self.last is None or ctx.s.tick - self.last > 2) and hasattr(self.part, "reset"):
            self.part.reset()
        self.last = ctx.s.tick
        return self.part.tick(ctx.state)

    def record(self):
        return {"need": self.need}

    def restore(self, r):
        self.need = r["need"]


class Navigator:
    """Turns the goal into velocities for the walk part, routes round things, lands on quiet feet, says aligned or blocked."""

    def __init__(self, ctx):
        self.walk, self.stance = ctx.parts.get("walk"), Stance(ctx.spec)
        self.precise = ctx.parts.get("precise") if self.walk else None
        self.cycle = getattr(self.walk, "cycle", CYCLE)
        self.shift, self.revs, self.last_walk, self.last_stand = [0.0, 0.0], 0, None, None
        self.arms, self.last_arms = Arms(ctx.spec), None         # shared with the tasks: one memory of where the arms were told to be
        self.scene()

    def scene(self):
        self.goal, self.state, self.trace = None, "none", deque(maxlen=self.cycle)
        self._fresh()

    def _fresh(self):
        self.path, self.route, self.sum, self.best, self.best_at, self.quiet, self.stop_at, self.why = None, None, [0.0, 0.0, 0.0], 1e9, None, 0, None, ""
        self.stops, self.fine, self.on_print = 0, False, 0

    # ---- goals
    def go(self, x, y, yaw, **how):
        """-> the goal's number. The same goal again (within 1.2 cm and 0.02 rad) keeps its number."""
        g = self.goal
        if g and math.hypot(g.x - x, g.y - y) < 0.012 and abs(core.wrap(g.yaw - yaw)) < 0.02:
            return g.rev
        self.revs += 1
        self.goal, self.state = Goal(self.revs, x, y, core.wrap(yaw), **how), "walking"
        self._fresh()
        return self.revs

    def drop(self):
        self.goal, self.state = None, "none"

    def facts(self, ctx):
        return {"nav_done": self.goal.rev if self.goal and self.state == "aligned" else 0}

    # ---- where am I, sway removed
    def _mean(self):
        t = self.trace
        n = len(t)
        x, y = sum(p[0] for p in t) / n, sum(p[1] for p in t) / n
        c, d = sum(math.cos(p[2]) for p in t), sum(math.sin(p[2]) for p in t)
        k = n // 2
        lead = 0.5
        if n >= 20:                                           # half a window forward again
            a, b = t[0], t[-1]
            x, y = x + lead * (b[0] - a[0]), y + lead * (b[1] - a[1])
            return x, y, core.wrap(math.atan2(d, c) + lead * core.wrap(b[2] - a[2]))
        return t[-1]

    def error(self, pose):
        g = self.goal
        dx, dy = g.x - pose[0], g.y - pose[1]
        c, n = math.cos(pose[2]), math.sin(pose[2])
        return c * dx + n * dy, c * dy - n * dx, core.wrap(g.yaw - pose[2])

    def observe(self, ctx):
        s = ctx.s
        self.trace.append((s.pos[0], s.pos[1], s.yaw))
        if self.goal and self.state == "walking" and s.standing and ctx.owner == "walk.goal":
            self._judge(ctx)

    def _judge(self, ctx):
        """Aligned, pressed against a counter near enough, or blocked."""
        g, s = self.goal, ctx.s
        ex, ey, ea = self.error((s.pos[0], s.pos[1], s.yaw))
        d = math.hypot(ex, ey)
        ok = abs(ea) < g.tol_yaw and d < (0.30 if g.only_heading else g.tol)
        if self.stop_at is not None:
            still = math.hypot(*s.vel[:2]) < 0.06 and abs(s.omega[2]) < 0.15 and min(s.fn) > 40
            self.quiet = self.quiet + 1 if still else 0
            if self.quiet >= SETTLE or s.tick - self.stop_at > 750:
                c, n = math.cos(s.yaw), math.sin(s.yaw)
                for k, e in enumerate((ex, ey)):               # what the body still moves while stopping, aimed off next time
                    self.shift[k] = max(-0.06, min(0.06, self.shift[k] - 0.3 * e))
                self.stops += 1
                if ok or self.stops > 3 and abs(ea) < 1.6 * g.tol_yaw and d < 1.6 * g.tol + 0.01:
                    self.state = "aligned"                         # after some tries near enough is good enough
                else:
                    self.stop_at, self.quiet = None, 0
            return
        size = d + 0.3 * abs(ea)
        if self.best_at is None or size < self.best - 0.02:
            self.best, self.best_at = size, s.tick
        stuck = s.tick - self.best_at
        if self.fine and self.precise.placed:
            self.on_print += 1
            if self.on_print >= 25:
                self.state = "aligned"
                return
        if stuck > (PATIENT if self.fine else PRESS) and abs(ea) < 1.6 * g.tol_yaw and d < 1.6 * g.tol + 0.01 and self.walk is not None:
            self.state = "aligned"                             # a counter is in the way and this is near enough
        elif stuck > STALL:
            a = g.yaw if d < 0.05 else math.atan2(g.y - s.pos[1], g.x - s.pos[0])
            room = ctx.modules.get("room")
            if room and d > 0.10 and "lidar" not in ctx.state.get("senses", {}):
                for u in (0.30, 0.40, 0.50):                   # blind to low things: remember a guessed patch
                    for v in (-0.2, -0.1, 0, 0.1, 0.2):
                        room.map.mark((s.pos[0] + u * math.cos(a) - v * math.sin(a), s.pos[1] + u * math.sin(a) + v * math.cos(a)), 0)
            self.state, self.why = "blocked", f"no headway for 4 s, {d:.2f} m and {ea:.2f} rad short"
            ctx.tell("nav.blocked", rev=g.rev, short=round(d, 3), turn=round(ea, 3))

    # ---- velocity
    def velocity(self, ctx):
        s, g = ctx.s, self.goal
        if g is None:                                          # dropped after this step was chosen
            return (0.0, 0.0, 0.0)
        pose = self._mean()
        ex, ey, ea = self.error(pose)
        d = math.hypot(ex, ey)
        near_enough = abs(ea) < 0.5 * g.tol_yaw + 0.01 and (d < 0.25 if g.only_heading else math.hypot(ex - self.shift[0], ey - self.shift[1]) < 0.6 * g.tol)
        if self.stop_at is not None:
            return (0.0, 0.0, 0.0)
        if near_enough:
            self.stop_at, self.quiet = s.tick, 0
            return (0.0, 0.0, 0.0)
        tx, ty = self._waypoint(ctx, pose, d)
        dx, dy = tx - pose[0], ty - pose[1]
        w = math.hypot(dx, dy)
        c, n = math.cos(pose[2]), math.sin(pose[2])
        fx, fy = c * dx + n * dy, c * dy - n * dx
        if d > 0.9:                                            # far: face the way it goes
            turn = math.atan2(fy, fx)
            speed = (FAR if d > 1.2 else NEAR) * max(0.0, math.cos(turn)) ** 2
            v = (speed, 0.0, 1.8 * turn)
        else:
            if d < 0.25:
                for k, e in enumerate((ex - self.shift[0], ey - self.shift[1], ea)):
                    self.sum[k] = max(-0.12, min(0.12, self.sum[k] + 0.4 * e * s.dt))
            speed = min(NEAR, 1.6 * w)
            v = [speed * fx / max(w, 1e-6) + self.sum[0], speed * fy / max(w, 1e-6) + self.sum[1], 1.8 * ea + 2 * self.sum[2]]
            v[1] = max(-0.3, min(0.3, v[1]))
        return (v[0], v[1], max(-MAX_TURN, min(MAX_TURN, v[2])))

    def _waypoint(self, ctx, pose, d):
        g, room = self.goal, ctx.modules.get("room")
        if room is None or d < 0.7:
            return g.x, g.y
        if self.route is None and self.path is None or self.path is not None and ctx.s.tick % 1000 == 0:
            if room.map.clear_line(pose[:2], (g.x, g.y)):
                self.path = [(g.x, g.y)]
            else:
                self.route = Route(room.map, pose[:2], (g.x, g.y))
        if self.route is not None:
            done = self.route.work()
            if done is not None:
                self.path, self.route = done, None
            elif not self.route.heap:
                self.path, self.route = [(g.x, g.y)], None
        if not self.path:
            return pose[0], pose[1]
        while len(self.path) > 1 and math.hypot(self.path[0][0] - pose[0], self.path[0][1] - pose[1]) < 0.35:
            self.path.pop(0)
        return self.path[0]

    # ---- proposals
    def propose(self, ctx):
        s = ctx.s
        if s.down:
            return []
        out = [{"id": "stand.still", "tier": TIER["stand"], "idle": True, "act": self.stand}]
        asked = ctx.state.get("goal", {}).get("vel")
        if asked and self.walk:                                 # driven from outside: a bench or a person
            out.append({"id": "walk.asked", "tier": TIER["stand"] + 0.5, "idle": True, "act": lambda c: self._walk(c, asked)})
        if self.goal and self.walk and self.state in ("walking", "blocked"):
            p = {"id": "walk.goal", "tier": TIER["walk"], "want": 0.9, "expect": {"nav_done": self.goal.rev}, "within": 15000,
                 "act": self._to_goal}
            if self.state == "blocked":
                p["fail"] = self.why
            out.append(p)
        return out

    def settled(self, ctx, r):
        if r["id"] == "walk.goal" and r["outcome"] == "missed" and self.state == "walking":
            self.state, self.why = "blocked", r.get("why", "")

    def _walk(self, ctx, vel):
        s = ctx.s
        if (self.last_walk is None or s.tick - self.last_walk > 2) and hasattr(self.walk, "reset"):
            self.walk.reset()
        self.last_walk = s.tick
        self.stance.reset()
        return self.walk.tick(ctx.state, tuple(vel))

    def _to_goal(self, ctx):
        """The fast walk covers the way, the precise one puts both feet on the last prints with the arms tucked."""
        g, s = self.goal, ctx.s
        if self.precise and g and not g.only_heading:
            ex, ey, ea = self.error((s.pos[0], s.pos[1], s.yaw))
            d = math.hypot(ex, ey)
            self.fine = d < (0.9 if self.fine else FINE) and abs(ea) < (1.2 if self.fine else 0.8)
            if self.fine:
                self.stop_at = None
                return self._precise(ctx, (g.x + AHEAD * math.cos(g.yaw), g.y + AHEAD * math.sin(g.yaw), g.yaw))
        return self._walk(ctx, self.velocity(ctx))

    def _precise(self, ctx, soles):
        s = ctx.s
        self.stance.reset()
        self.take_arms(ctx)
        for side in (0, 1):
            self.arms.joints(side, arm_pose(TUCK, side), s.dt, rate=1.5)
            self.arms.fingers(side, FLAT, s.dt)
        up = self.arms.upper(s)
        out = {k: np.array(v, float) for k, v in self.precise.tick(ctx.state, stance=soles, arms=up["q"][3:17]).items()}
        for k in ("q", "kp", "kd", "tau"):
            out[k][15:] = up[k][3:]
        return out

    def stand(self, ctx):
        """Learned legs stand by stepping, planted legs by not moving. A quiet body gets the planted ones."""
        s = ctx.s
        planted = self.last_stand is not None and s.tick - self.last_stand <= 2
        if self.walk and not (planted and s.margin > -0.02) and not (s.margin > 0.02 and math.hypot(*s.com_vel) < CALM and min(s.fn) > 60):
            self.last_stand = None
            return self._walk(ctx, (0.0, 0.0, 0.0))
        self.last_stand = s.tick
        self.take_arms(ctx)
        for side in (0, 1):                                     # hanging hands clear a counter edge, held-out ones hook under it
            self.arms.joints(side, arm_pose(TUCK, side), s.dt)
            self.arms.fingers(side, FLAT, s.dt)
        return self.stance.command(s, self.arms.upper(s))

    def take_arms(self, ctx):
        if self.last_arms is None or ctx.s.tick - self.last_arms > 2:
            self.arms.begin(ctx)
        self.last_arms = ctx.s.tick

    def record(self):
        """The goal, how far it got and what the feet have learned. The walk restarts from the pose it finds."""
        g = self.goal
        return {"revs": self.revs, "state": self.state, "shift": [round(v, 3) for v in self.shift], "goal": g and list(g.__dict__.items())}

    def restore(self, r):
        self.revs, self.state, self.shift = r["revs"], r["state"], list(r["shift"])
        self.goal = Goal(**dict(r["goal"])) if r["goal"] else None
        self._fresh()
