"""Standing, stepping and crouching: one learned policy behind one object, shared by idle, nav and manipulation."""
from loco_policy import PolicyRunner, VMAX


def limit_velocity(vf, vl, wz):
    """Scale (forward, lateral) together so the direction survives saturation."""
    k = max(1., abs(vf) / (VMAX[0] if vf >= 0 else VMAX[1]), abs(vl) / VMAX[2])
    return vf / k, vl / k, max(-VMAX[3], min(VMAX[3], wz))


class Balance:
    """The single owner of the locomotion policy's clock, last action and arm slew, and the idle tier.

    nav calls move(), tasks call stand(); whoever drives the legs first in a tick owns that tick.
    """
    ARM_RATE = 1.5 * .002   # rad per tick, the trained external-arm slew

    def __init__(self, ctx):
        self.ctx, self.robot = ctx, ctx.robot
        self.run = PolicyRunner('loco_policy', self.robot.q_min, self.robot.q_max)
        self.reset()

    def reset(self, *_):
        self.run.reset()
        self.tick, self.cmd, self.upper = None, [0., 0., 0.], None

    def _enter(self, state):
        """A tick gap means another rung drove the body, so recurrent state is stale."""
        t = state.get('tick', 0)
        if self.tick is None or not 0 <= t - self.tick <= 2:
            self.run.reset()
            self.cmd, self.upper = [0., 0., 0.], None
        self.tick = t

    def move(self, state, vf, vl, wz, accel=(1.5, 4.0), upper=None):
        """Velocity command in the heading frame. Returns (q29, kp29, kd29) with learned arm swing, or `upper` slewed in."""
        self._enter(state)
        goal = limit_velocity(vf, vl, wz)
        for i, a in enumerate((accel[0], accel[0], accel[1])):
            step = a * .002
            self.cmd[i] += max(-step, min(step, goal[i] - self.cmd[i]))
        if not any(goal) and sum(map(abs, self.cmd)) < .06:
            self.cmd = [0., 0., 0.]
        return self._out(self.run.step(state, self.cmd, 0., self._slew(state, upper)))

    def stand(self, state, upper=None, dh=0.):
        """Stand still. `upper` is 17 targets (waist 12..14, arms 15..28) the caller owns; legs stay learned."""
        self._enter(state)
        self._slew(state, upper)
        self.cmd = [0., 0., 0.]
        return self._out(self.run.step(state, self.cmd, dh, self.upper))

    def _slew(self, state, upper):
        if upper is None:
            self.upper = None
        else:
            now, r = self.upper or state['motors']['q'][12:29], self.ARM_RATE
            self.upper = [a + max(-r, min(r, b - a)) for a, b in zip(now, upper)]
        return self.upper

    def _out(self, q):
        n = self.run.net
        return q, n.kp[:29], n.kd[:29]

    def act(self, state, legs_and_upper, hands=None):
        """43-motor wire command from a (q29, kp29, kd29) triple plus optional (q14, kp14, kd14) hands."""
        q, kp, kd = legs_and_upper
        n, m = self.run.net, state['motors']
        hq, hp, hd = hands or ([0.] * 14, n.kp[29:], n.kd[29:])
        return self.robot.act(q + list(hq), kp + list(hp), kd + list(hd), m['q'], m['dq'])


    def free(self, state):
        """True when the legs may be driven this tick: upright, telemetry good, no getup in progress."""
        g = self.ctx.getup
        return state['body'].get('valid', True) and not state['derived']['down'] and not (g is not None and g.active)

    def propose(self, state):
        if not self.free(state) or self.tick == state.get('tick', 0):
            return None
        return {'stand': {'act': self.act(state, self.stand(state)), 'role': 'idle', 'want': .25}}
