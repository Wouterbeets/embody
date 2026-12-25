"""The step sequencer: goes through a skill's steps and moves the reference.

Contract
  Inputs   self.skill['steps'] (keys explained in `manip.py`), self.t (s in this step), meas (tool place, m), self.err (m), self.force (N).
  Outputs  self.p_ref, R_ref (reference of the hand, fixture axes) or, for `park`, self.q_ref (rad); the settings a step
           carries over (hand, tool, w, lean, h ...); self.log.
  Start    _next takes up a step; a changed `side` hands over to the other arm.
  End      park: after `t`. Moves: after `t`, once the error is within `need`, or nothing resists for 0.6 s, or `wait` is over; `along` when stuck; `slack` when
           further behind than that. probe: see `hand_probe.py`. After the last step `done`.
  Failure  jam: fingers closed on nothing, judged at an arc begun with 'clamp', or after PULLED of a step with `again`;
           or an error over `fail` at the end of a step.
  Used by  `manip.py` calls _advance on every tick; `hand_command.py` follows the reference.
  Numbers  SHUT (rad), PULLED (share of the step); defaults in the code: need 0.02 m, wait 0.6 s, slack and fail 9.9 m (off).
"""
import math

from robot_core import DT, WAIST, mat_mul as mul
from hand_joints import ARM, HAND, JOINTS, SIGN
from hand_math import hand_rot, rot, rotlog, smooth, transpose
from hand_poses import side_pose
from hand_shapes import Hand

SHUT = 0.015                                # rad short of fully clamped; on air every finger ends within 0.01
PULLED = 0.5                                # share of a pull after which the grip is checked again


class Steps:
    """Share of ManipServo: the step sequencer."""

    def _next(self, state):
        self.i += 1
        steps = self.skill['steps']
        if self.i >= len(steps):
            self.done = True
            self.i = len(steps) - 1
            return
        s = self.seg = steps[self.i]
        if 'arc' in s and self.shape == 'clamp':
            self._check_grip(state, 'grip')
        if s.get('side', self.side) != self.side:        # the other hand takes over; this one parks itself
            self.idle = (self.shape, self.ap) if s.get('keep') else None        # `keep`: it stays where it is, fingers as they are
            self.side, self.p_ref, self.parks, self.trail = s['side'], None, [], []
            self.offset = [0.0, self.offset[1], 0.0]     # how deep the front stands was felt for both hands; sideways and up belong to the grip
            self.integ, self.give, self.force = [0.0] * 3, [0.0] * 3, [0.0] * 3
            self.meas, self.R_meas = self._measure(state, self.kin)
        self.offset = [a + b for a, b in zip(self.offset, s.get('shift', (0.0, 0.0, 0.0)))]
        self.t, self.stalled, self.speed, self.last = 0.0, 0, s.get('v', 0.06), None
        self.shape, self.ap = s.get('hand', self.shape), s.get('ap', self.ap)
        self.w, self.stiff = tuple(s.get('w', self.w)), s.get('stiff', self.stiff)
        self.waist, self.lean, self.h = s.get('waist', self.waist), s.get('lean', self.lean), s.get('h', self.h)
        self.bow, self.tall, self.tilt = s.get('bow', self.bow), s.get('tall', self.tall), s.get('tilt', self.tilt)
        self.twist, self.elbow = s.get('twist', self.twist), s.get('elbow', self.elbow)
        self.kept = [self.q_ref[j] for j in JOINTS[self.side]] if s.get('stay') else None
        if s.get('tool', self.tool) != self.tool:
            self.tool, self.p_ref = s['tool'], None
        self.integ = [0.0, 0.0, 0.0] if 'park' in s else self.integ
        if 'park' in s:
            self.parks = [s['park']] if self.trail else self.parks + [s['park']]
            self.trail = []
            self.p_ref = None
            self.q0 = [self.q_ref[j] for j in ARM[self.side]]
            self.w0 = [self.q_ref[j] for j in WAIST]
            return
        if self.p_ref is None:
            p, self.R_ref = self._measure(state, self.kin)
            self.p_ref = [p[i] - self.offset[i] for i in (0, 1, 2)]
            self.integ = [0.0, 0.0, 0.0]
        self.p0, self.R0 = list(self.p_ref), self.R_ref
        self.R1 = self.R_ref
        if 'o' in s:
            o = s['o']
            self.R1 = hand_rot(*o)
        elif 'R' in s:
            self.R1 = s['R']
        self.dlog = rotlog(mul(self.R1, transpose(self.R0)))

    def _check_grip(self, state, word):
        """Fingers that shut all the way hold nothing, so why go on. Before the pull that can deceive both ways (a thin bar reads as
        empty, air as full while a finger leans on the door): steps with `again` are judged only once they have pulled."""
        q = state['motors']['q']
        gap = max(abs(SIGN[self.side] * q[j] - v) for j, v in zip(HAND[self.side], Hand.SHAPES['clamp']))
        self.empty = gap < SHUT
        self.jam = self.jam or self.empty and (word == 'pull' or 'again' not in self.seg)
        self.log.append((word, self.i, round(gap, 3)))

    def _reference(self, s, k):
        """Reference at normalised time k for Cartesian segments."""
        if 'to' in s:
            p1 = s['to']
        elif 'by' in s:
            p1 = [self.p0[i] + s['by'][i] for i in (0, 1, 2)]
        elif 'arc' in s:
            cx, cy = s['arc']
            a = math.radians(s['deg']) * k
            c, n = math.cos(a), math.sin(a)
            dx, dy = self.p0[0] - cx, self.p0[1] - cy
            self.p_ref = [cx + c * dx - n * dy, cy + n * dx + c * dy, self.p0[2] + s.get('dz', 0.0) * k]
            self.R_ref = mul(rot(2, a * s.get('turn', 1.0)), self.R0)
            return
        else:
            p1 = self.p0
        self.p_ref = [self.p0[i] + k * (p1[i] - self.p0[i]) for i in (0, 1, 2)]
        n = math.sqrt(sum(c * c for c in self.dlog))
        if n > 1e-6:
            ax = [c / n for c in self.dlog]
            a = n * k
            c, d, v = math.cos(a), math.sin(a), 1 - math.cos(a)
            x, y, z = ax
            E = [[c + x * x * v, x * y * v - z * d, x * z * v + y * d],
                 [y * x * v + z * d, c + y * y * v, y * z * v - x * d],
                 [z * x * v - y * d, z * y * v + x * d, c + z * z * v]]
            self.R_ref = mul(E, self.R0)

    def _advance(self, state, meas):
        s = self.seg
        self.t += DT
        dur = s.get('t', 0.0) or s.get('hold', 0.0) or 1e-3
        if 'park' in s:
            self._park(state, s, dur)
            return
        if 'probe' in s:
            self._probe(state, meas, s)
            return
        if 'again' in s and self.t - DT < PULLED * dur <= self.t:
            self._check_grip(state, 'pull')
        self._reference(s, smooth(self.t / dur))
        late = self.t - dur
        if self.err > s.get('slack', 9.9) and self.t > 0.3:      # out of reach: more would only wind the arm up against the own torso
            self.log.append(('reach', self.i, round(self.err, 3)))
            self.p_ref = [meas[i] - self.offset[i] for i in (0, 1, 2)]
            self.integ = [0.0, 0.0, 0.0]
            self._next(state)
            return
        idle = late > 0.6 and math.dist(self.force, (0, 0, 0)) < 4.0     # nothing resists: waiting gains nothing
        if s.get('along'):                               # a push that no longer moves anything is on the wrong thing
            if self.last is None or math.dist(meas, self.last) > 0.006:
                self.last, self.stalled = meas, 0
            self.stalled += 1
            idle = idle or self.t > 1.5 and self.stalled > 1000
        if late >= 0 and (self.err <= s.get('need', 0.02) or idle or late > s.get('wait', 0.6)):
            if self.err > s.get('fail', 9.9):
                self.jam = True
            self.log.append((self.i, round(self.err, 3)))
            self._next(state)

    def _park(self, state, s, dur):
        """One tick of a park step: arm and waist joints on a minimum-jerk path from where they were."""
        k = smooth(self.t / dur)
        goal = side_pose(s['park'], self.side) if isinstance(s['park'], str) else s['park']
        for j, a, b in zip(ARM[self.side], self.q0, goal):
            self.q_ref[j] = a + k * (b - a)
        for j, a, b in zip(WAIST, self.w0, s.get('torso', (0.0, 0.0, 0.0))):
            self.q_ref[j] = a + k * (b - a)
        if self.t >= dur:
            self._next(state)
