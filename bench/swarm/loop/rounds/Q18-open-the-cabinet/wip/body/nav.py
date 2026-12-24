"""Pose tracking on the learned velocity gait. One leg per goal revision; tolerances come only from the goal."""
import math
from collections import deque
from dataclasses import replace

from manip import side_pose
from robot_core import clamp, wrap

CYCLE = 345          # ticks in one gait cycle (1.45 Hz)
SETTLE = 250         # ticks standing before the landing is judged
TUCK = [0., 0., 0.] + side_pose('back', 'l') + side_pose('back', 'r')     # a swinging hand hooks under a counter lip
TUCK_AT = (.6, .8)   # metres to a stance goal: tuck inside the first, release beyond the second
STALL = 2000         # ticks without headway before the way counts as blocked
PRESSED = 600        # ticks without headway, already near the goal, before planting there (a counter is in the way)
CLEAR = .05          # m between the body and what stopped it at the side, once the goal has given way
LOOK_SHORT = .30     # a look needs the heading, not the place: once there, leaning back onto a bar stool may shove it this far (m) and the view still counts
LOOK_LOST = 2        # times a look may be pushed off its place before that viewpoint counts as blocked


class CycleMean:
    """Mean pose over exactly one gait cycle, led forward half a cycle, so sway and yaw ripple cancel."""

    def __init__(self):
        self.reset()

    def reset(self):
        self.h, self.sum, self.yaw = deque(), [0., 0., 0.], None

    def push(self, x, y, yaw):
        self.yaw = yaw if self.yaw is None else self.yaw + wrap(yaw - self.yaw)
        p = (x, y, self.yaw)
        self.h.append(p)
        for i in range(3):
            self.sum[i] += p[i]
        if len(self.h) > CYCLE:
            old = self.h.popleft()
            for i in range(3):
                self.sum[i] -= old[i]

    def pose(self):
        n, a, b = len(self.h), self.h[0], self.h[-1]
        return tuple(self.sum[i] / n + .5 * (b[i] - a[i]) for i in range(3))


class Navigator:
    KP, KY, TRIM, TRIM_Y = 1.6, 2.0, .35, 1.5

    def __init__(self, ctx):
        self.ctx, self.bus, self.mean = ctx, ctx.bus, CycleMean()
        self.events, self.legs = [], 0      # goal revisions since the last verdict: many in one walk mean the goal itself keeps moving
        self.reset()

    def reset(self, *_):
        self.mean.reset()
        self.last_tick, self.shift = None, [0., 0., 0.]     # measured pose change from stopping, body frame
        self._leg(None)

    def _leg(self, rev):
        """Every goal revision, including a pure-yaw change, starts with nothing carried over."""
        self.rev, self.route, self.mode, self.t, self.legs = rev, None, 'go', 0, self.legs + 1
        self.trim, self.best, self.best_t, self.blocked = [0., 0., 0.], None, 0, False
        self.aligned = self.pressed = self.tucked = False
        self.lost, self.over = 0, 0.

    def on_result(self, r):
        """A walk that missed says what it was after and where it got, so that the reason need not be guessed afterwards."""
        if r.get('id') != 'nav_walk':
            return
        g, h = self.bus.goal, self.mean.h
        if not r['kept'] and g is not None and h:
            self.events.append({'name': 'nav.miss', 'payload': {
                'goal': [g.goal_id, g.x, g.y, g.yaw], 'pose': [round(v, 3) for v in self.mean.pose()], 'mode': self.mode, 'legs': self.legs,
                'stuck': self.best_t, 'trim': [round(v, 3) for v in self.trim], 'route': self.route and [[round(c, 2) for c in p] for p in self.route[:4]]}})
        self.legs = 0

    def pop_events(self):
        out, self.events = self.events, []
        return out

    def _error(self, goal, pose):
        dx, dy = goal.x - pose[0], goal.y - pose[1]
        return dx, dy, math.hypot(dx, dy), wrap(goal.yaw - pose[2])

    def observe(self, state):
        d, b, goal = state['derived'], state['body'], self.bus.goal
        tick = state.get('tick', 0)
        if d['down'] or not b.get('valid', True) or (self.last_tick is not None and tick - self.last_tick > 2):
            self.mean.reset()
            self._leg(self.bus.rev)
        self.last_tick = tick
        self.mean.push(b['pelvis_pos'][0], b['pelvis_pos'][1], d['yaw'])
        if goal is None:
            self.aligned = False
        else:
            if self.bus.rev != self.rev:
                self._leg(self.bus.rev)
            self._judge(self._slid(goal))
            self.bus.report(self.rev, self.aligned, self.blocked)
        state['nav_aligned'], state['nav_blocked'] = self.aligned, self.blocked

    def _aim(self, goal):
        """Where to stop walking so that the settled stance, not the last step, lands on the goal."""
        c, s, (f, l, y) = math.cos(goal.yaw), math.sin(goal.yaw), self.shift
        return replace(goal, x=goal.x - c * f + s * l, y=goal.y - s * f - c * l, yaw=wrap(goal.yaw - y))

    def _learn_shift(self, pose):
        dx, dy, c, s = pose[0] - self.stop[0], pose[1] - self.stop[1], math.cos(pose[2]), math.sin(pose[2])
        new = (c * dx + s * dy, c * dy - s * dx, wrap(pose[2] - self.stop[2]))
        self.shift = [clamp(.5 * o + .5 * n, -b, b) for o, n, b in zip(self.shift, new, (.05, .05, .12))]

    def _slid(self, goal):
        """The goal, moved over to the side as far as furniture beside the body made it (`_give_way`)."""
        return goal if not self.over else replace(goal, x=goal.x + self.over * math.sin(goal.yaw), y=goal.y - self.over * math.cos(goal.yaw))

    def _give_way(self, goal, pose):
        """Stopped with the goal still to one side: something stands there (a stove, a wall). Where the task has room that way (goal.slack,
        + right, - left) the goal comes over to the body and a little clear of the thing, instead of the body leaning on it."""
        right = (pose[0] - goal.x) * math.sin(goal.yaw) - (pose[1] - goal.y) * math.cos(goal.yaw)
        way = math.copysign(1., goal.slack)
        room = abs(goal.slack) - abs(self.over)
        if goal.slack and .02 < right * way and room > .01:
            self.over += way * min(right * way + CLEAR, room)
            self.route, self.trim, self.best, self.best_t = None, [0., 0., 0.], None, 0

    def _judge(self, goal):
        pose = self.mean.pose()
        _, _, dist, ye = self._error(goal, pose)
        self.t += 1
        inside = lambda k: dist <= k * goal.pos_tol and abs(ye) <= k * goal.yaw_tol
        close = inside(1.6) or goal.mode == 'look' and dist <= LOOK_SHORT and abs(ye) <= 1.6 * goal.yaw_tol
        if self.mode == 'go':
            _, _, da, ya = self._error(self._aim(goal), pose)
            there = da <= .5 * goal.pos_tol and abs(ya) <= .5 * goal.yaw_tol
            if self.t > 50 and (there or self.best_t >= PRESSED and self.best_t % PRESSED == 0 and close):
                self.pressed = not there
                self.mode, self.t, self.stop = 'land', 0, pose
        elif self.mode == 'land':
            if self.t >= SETTLE + CYCLE // 2:
                if not self.pressed:            # a stop against furniture says nothing about the free landing
                    self._learn_shift(pose)
                ok = close if self.pressed or goal.mode == 'look' else inside(1.)  # the same band the hold is kept in
                self.mode, self.t, self.aligned = ('hold' if ok else 'go'), 0, ok
        elif not close:             # held stance was pushed off
            self.mode, self.t, self.aligned, self.lost = 'go', 0, False, self.lost + 1
        remain = dist + .3 * abs(ye)
        if self.best is None or remain < self.best - .02 or self.mode == 'hold':
            self.best, self.best_t, self.blocked = remain, 0, False
        elif self.mode == 'go':
            self.best_t += 1
            if self.best_t == PRESSED:
                self._give_way(goal, pose)
            if self.best_t == STALL:
                self.blocked, self.best, self.best_t = True, None, 0
                obs, (dx, dy, n, _) = getattr(self.ctx, 'obstacles', None), self._error(goal, pose)
                if obs is not None and n > .1:
                    obs.snag(pose[0], pose[1], dx / n, dy / n)
                self.route = None
        if goal.mode == 'look' and self.lost >= LOOK_LOST:
            self.blocked, self.lost, self.best, self.best_t = True, 0, None, 0     # one pulse, like a stall

    def _target(self, goal, pose):
        """Next waypoint, or the goal itself once the route is spent."""
        obs = getattr(self.ctx, 'obstacles', None)
        far = math.hypot(goal.x - pose[0], goal.y - pose[1]) > .5
        if self.route is None:
            way = obs.route(pose[:2], (goal.x, goal.y)) if obs is not None and far else []
            if way is None:         # still searching: face the goal, do not walk into the unknown
                return (goal.x, goal.y), False, True
            self.route = [p[:2] for p in way if math.hypot(p[0] - goal.x, p[1] - goal.y) > .15]
        while self.route and math.hypot(self.route[0][0] - pose[0], self.route[0][1] - pose[1]) < .16:
            self.route.pop(0)
        return (self.route[0], False, False) if self.route else ((goal.x, goal.y), True, False)

    def velocity(self, goal, yaw_now):
        """Body-heading (vf, vl, wz) toward the goal."""
        pose = self.mean.pose()
        (tx, ty), final, wait = self._target(goal, pose)
        dx, dy = tx - pose[0], ty - pose[1]
        dist = math.hypot(dx, dy)
        way = [*(self.route or []), (goal.x, goal.y)]
        left = dist + sum(math.dist(a, b) for a, b in zip(way, way[1:]))
        face = goal.yaw if final and dist < .9 else math.atan2(dy, dx)
        ye = wrap(face - pose[2])
        if final and dist < .15:
            for i, e in enumerate((dx, dy)):
                self.trim[i] = clamp(self.trim[i] + self.TRIM * e * .002, -.08, .08)
        else:
            self.trim[:2] = 0., 0.
        # Small yaw commands are the ones a learned gait tracks worst; integrate them out near the heading.
        self.trim[2] = clamp(self.trim[2] + self.TRIM_Y * ye * .002, -.5, .5) if abs(ye) < .35 else 0.
        cap = 0. if wait else .8 if left > 1.2 else .4
        sp = min(cap, self.KP * dist)
        if not (final and dist < .9):
            sp *= max(0., math.cos(ye)) ** 3
        ux, uy = (dx / dist, dy / dist) if dist > 1e-6 else (0., 0.)
        vx, vy = sp * ux + self.trim[0], sp * uy + self.trim[1]
        c, s = math.cos(yaw_now), math.sin(yaw_now)
        return c * vx + s * vy, c * vy - s * vx, clamp(self.KY * ye + self.trim[2], -1.0, 1.0)

    def propose(self, state):
        goal, d = self.bus.goal, state['derived']
        body = self.ctx.balance
        if goal is None or self.aligned or body is None or not body.free(state):
            return None
        goal = self._slid(goal)
        dist = self._error(goal, self.mean.pose())[2]
        self.tucked = goal.mode == 'stance' and dist < TUCK_AT[self.tucked]
        arms = TUCK if self.tucked else None
        if self.mode == 'land':
            out = body.stand(state, arms)
        else:
            out = body.move(state, *self.velocity(self._aim(goal), d['yaw']), upper=arms)
        return {'nav_walk': {'act': body.act(state, out), 'expect': {'nav_aligned': True}, 'fail': {'nav_blocked': True},
                             'within': int(3000 + 2500 * dist), 'want': .8, 'role': 'nav', 'tier': 2}}
