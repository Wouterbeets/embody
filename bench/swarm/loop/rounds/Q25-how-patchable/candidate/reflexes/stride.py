"""STRIDE: the plan of a step. Press under the standing foot to stay on plan, and put the next foot where it catches the fall.

reads   pos vel foot heading turn speed stance since_step steps capture fall_rate knee weak slippery tired weak_hip gives raise_by foot_ahead phase lifted_at
writes  off_plan cop height lower_by phase step_time foothold foot_yaw clearance foot_ahead toe heel half_width carries swings
starts  with every lift of a foot
ends    when that foot has landed (swing.landed)
The robot is an inverted pendulum: the distance of the capture point from the pressure point grows by exp(fall_rate * t). A steady walk has one
right distance at the start of a step (`start`).
On a slippery foot the step is shorter in time and the pressure rolls from heel to toe under the body, so that it pushes less sideways.
Both feet share the speed at the change of feet, so the two kinds of step fit together. What is left of the error at the end of the step moves the foothold by the same amount.
"""
from cmath import rect
from math import atan2, cosh, exp, sinh, sqrt

from contract import DT, Promise, clip

STEP_TIME = .28             # s
WIDTH = .20                 # m between the feet of a steady walk
HEIGHT = .80                # m, pelvis
AHEAD = .03                 # m: pressure point ahead of the ankle
AHEAD_WEAK = .035           # m more on a weak knee, which unloads it
PUSH = 2.                   # pressure moves this many times off_plan
PRESS_X, PRESS_X_WEAK, PRESS_Y = (-.08, .09), (-.08, .055), .035       # m: how far it may move, also on a weak knee, and sideways
SOLE = .14, -.07, .048      # m: toe, heel, half width the solver may press on
SHORT = -.07                 # share of the step time saved on a slippery foot
LONGER_TIRED = .10          # share of the step time added when the motors are tired: a leg swings slower
LONGER_WEAK_HIP = .15       # the same with a weak hip pitch motor
ROLL = .13                  # m from heel to toe that the pressure rolls on a slippery foot
NARROW = .0                # m less between the feet when one is slippery
PRESS_X_ROLL = -.09, .105   # m: how far the pressure may be from its middle place while it rolls
NEAR, FAR = .13, .58        # m: sideways distance of the feet. Below 0.13 the legs touch
LONGEST = .80               # m, step
LEG = .785                  # m, hip to ankle when almost straight
FOLLOW = .12                # share of a new foothold taken over per tick
WEAK = .72                  # a knee below this share of its strength walks in the weak way


class Stride:
    PROMISES = [
        Promise("stride: capture point within 12 cm of the plan (m off)", lambda n: abs(n.off_plan) < .12, lambda n: abs(n.off_plan),
                when=lambda n: n.mode == "walk" and n.steps > 1 and n.since_step > .03),
        Promise("stride: next foothold within reach (m)", lambda n: abs(n.foothold - complex(*n.foot[n.stance][:2])) < LONGEST - .02,
                lambda n: abs(n.foothold - complex(*n.foot[n.stance][:2])), when=lambda n: n.mode == "walk" and .85 < n.phase < .9),
    ]

    def reset(self, n):
        n.steps, n.lower_by, n.phase = 0, 0., 0.
        n.off_plan = 0j

    def rolls(self, n, k):
        """0 to 1: on a slippery foot, under a weak hip, or with tired motors, the pressure rolls from heel to toe."""
        return max(n.slippery[k], n.tired, n.weak_hip if n.gives[2 + 6 * k] < 1. else 0.)

    def shape(self, n, k, turn):
        """Step on foot k: its time, speed of the rolling pressure, and at its start the capture point ahead of and beside the ankle:
        the part that rolls along, then the part that grows."""
        w, slip = n.fall_rate, n.slippery
        times = [STEP_TIME * (1 - SHORT * s) * (1 + max(LONGER_TIRED * n.tired, LONGER_WEAK_HIP * n.weak_hip)) for s in slip]
        T, h = times[k], w * times[k] / 2
        roll = ROLL * self.rolls(n, k) / T
        change = n.speed * STEP_TIME * w / (2 * sinh(w * STEP_TIME / 2)) * cosh(w * STEP_TIME / 2)      # speed at the change of feet
        travel = 2 * (change - roll) / w * sinh(h) / cosh(h) / (exp(2 * h) - rect(1, turn * T))
        o = w * times[1 - k] / 2
        wide = (WIDTH - NARROW * max(slip)) / (cosh(h) + sinh(h) / sinh(o) * cosh(o))
        return T, roll, roll / w - roll * T / 2 if roll else 0., travel, wide * exp(-h)

    def press(self, n, capture, plan, ankle, foot_dir, rolled=0.):
        """The pressure point that pushes the capture point back to the plan, kept on the sole."""
        push = (capture - plan) * PUSH / foot_dir
        lo, hi = PRESS_X_WEAK if n.weak > .5 and n.knee[n.stance] < WEAK else PRESS_X
        if self.rolls(n, n.stance) > 0:
            lo, hi = PRESS_X_ROLL
        return ankle + foot_dir * complex(clip(push.real + rolled, lo, hi), clip(push.imag, -PRESS_Y, PRESS_Y))

    def run(self, n):
        stance, other, w = n.stance, 1 - n.stance, n.fall_rate
        side = 1 if stance == 0 else -1                 # +1: the left foot carries
        foot = n.foot[stance]
        sole = complex(foot[0], foot[1])
        n.height = HEIGHT + n.raise_by - n.lower_by
        n.toe, n.heel, n.half_width = SOLE
        n.carries, n.swings = (1 - stance, stance), other
        foot_dir = rect(1, atan2(foot[9], foot[6]))
        T, roll, ride, travel, sway = self.shape(n, stance, n.turn)
        _, _, ride_next, travel_next, sway_next = self.shape(n, other, n.turn)
        angle = n.heading + n.turn * (T / 2 - n.since_step)                     # direction of this step
        forward, turned = rect(1, angle), rect(1, n.turn * T)
        ahead = [AHEAD + (AHEAD_WEAK * n.weak if n.knee[k] < WEAK else 0.) for k in (0, 1)]

        # where the plan has the capture point now
        ankle = sole + foot_dir * ahead[stance]
        start = forward * (travel - 1j * side * sway)
        t = min(n.since_step, T)
        n.phase = min(n.phase + DT / n.step_time, 1.)
        plan = ankle + foot_dir * (ride + roll * t) + start * exp(w * t)
        n.off_plan = n.capture - plan
        n.cop = self.press(n, n.capture, plan, ankle, foot_dir, roll * (t - T / 2))

        # where it will be at touchdown, if the foot keeps pressing like this
        left, end = (1 - n.phase) * n.step_time, n.capture
        if left > 0:
            h = left / 6
            for i in range(6):
                then = min(t + i * h, T)
                p = self.press(n, end, ankle + foot_dir * (ride + roll * then) + start * exp(w * (t + i * h)), ankle, foot_dir, roll * (then - T / 2))
                end = p + (end - p) * exp(w * h)

        # the next foot goes where the following step starts right
        n.foot_yaw = angle + n.turn * T
        toes = rect(1, n.foot_yaw)
        goal = end - forward * turned * (travel_next + 1j * side * sway_next) - toes * (ahead[other] + n.foot_ahead + ride_next)
        if n.since_step <= .05 < n.since_step + DT and n.steps > 1:             # once a step: learn how far ahead the foot really lands
            n.foot_ahead = clip(n.foot_ahead - .3 * (n.off_plan / forward).real, -.03, .12)
        n.foothold = goal if n.foothold is None else self.goal + (goal - self.goal) * FOLLOW
        self.goal = n.foothold

        # keep it apart from the standing leg and within reach
        step = (self.goal - sole) / forward
        apart = clip(-side * step.imag, NEAR - .12 * clip((step.real - .28) / .15, 0, 1), FAR)
        came_from = -side * ((complex(*n.lifted_at) - sole) / forward).imag
        n.clearance = clip(.165 - .5 * (apart + came_from), 0, .12)
        slower_weak = .13 * n.weak if n.knee[stance] < WEAK else 0
        n.step_time = clip(T * (1 - .8 * max(0., step.real - .66) - .6 * max(0., apart - .32)), .8 * T, T) * (1 - slower_weak)
        n.lower_by += (clip(.6 * (step.real - .60), 0, .06) - n.lower_by) * DT / .04
        hip = ((complex(n.pos[0] + n.vel[0] * left, n.pos[1] + n.vel[1] * left) - sole) / forward).real
        hip_height = min(n.pos[2], n.height) - .135
        reach = hip + sqrt(max(LEG ** 2 - hip_height ** 2, .04))
        n.foothold = sole + forward * complex(clip(step.real, -.6, clip(reach, .45, LONGEST)), -side * apart)
