"""WEAK KNEE: learn from every step how much of its torque each knee really gives, ask it for more, and walk more gently on it.

adapt_walk  reads   knee weak          writes  weak raise_by
learn       reads   mode since_step stance com_vel torque vertical q mass cap      writes  knee knee_gain trunk_mass
starts  a knee gives less than 72% (weak goes from 0 to 1 at 60%, over 0.3 s)
ends    when it is stronger again
The centre of mass rises less than planned when the standing knee is weak. When both knees seem weak together, the load is heavier instead.
"""
from math import sin

from contract import DT, Promise, clip

WEAK_AT, WEAK_FULLY = .72, .60      # share of the torque
SMOOTH = .3                         # s
RAISE = .03                         # m: a straighter knee needs less torque
LEARN = .03                         # share of the error per tick
LEAST, MOST = .36, 1.1              # believable strength
MIN_TORQUE, MIN_BEND = 35, .4       # Nm, rad: with less the knee tells nothing
WINDOW = 14                         # ticks over which speed is compared
MASS_MIN, MASS_MAX = 31., 50.       # kg, trunk with load


class WeakKnee:
    PROMISES = [Promise("weak_knee: the body rises as planned (m/s2 missing)", lambda n: abs(n.rise_missing) < 3., lambda n: n.rise_missing,
                        when=lambda n: n.mode == "walk" and .2 < n.since_step < .21)]

    def reset(self, n):
        n.raise_by, n.rise_missing, self.recent = 0., 0., []

    def adapt_walk(self, n):
        n.weak += (clip((WEAK_AT - min(n.knee)) / (WEAK_AT - WEAK_FULLY), 0, 1) - n.weak) * DT / SMOOTH
        n.raise_by = RAISE * n.weak

    def learn(self, n):
        if n.mode != "walk" or n.since_step == 0.:
            self.recent = []
        if n.mode != "walk" or n.cap < 1.:              # tired motors look like weak knees or a load
            return
        self.recent = (self.recent + [(n.com_vel[2], n.vertical)])[-WINDOW:]
        if n.since_step < .05 or len(self.recent) < WINDOW:
            return
        k, r = n.stance, self.recent
        torque, bend = -n.torque[3 + 6 * k], n.q[3 + 6 * k]
        if torque < MIN_TORQUE or bend < MIN_BEND:
            return
        rose = (sum(v for v, _ in r[-3:]) - sum(v for v, _ in r[:3])) / 3 / ((WINDOW - 3) * DT)
        n.rise_missing = rose - sum(a for _, a in r[1:-2]) / (WINDOW - 3)
        wrong = n.rise_missing * n.mass * .4 * sin(bend / 2) / max(torque, 60)
        n.knee[k] = clip(n.knee[k] * (1 + LEARN * clip(wrong, -.7, .7)), LEAST, MOST)
        best = max(n.knee)
        if best < .98 and min(n.knee) > .6 * best:
            n.trunk_mass = min(n.trunk_mass + .02 * (.98 - best) * n.mass, MASS_MAX)
        elif best > 1.03 and n.trunk_mass > MASS_MIN:
            n.trunk_mass = max(n.trunk_mass - .02 * (best - 1.03) * n.mass, MASS_MIN)
        n.knee_gain[k] = 1 / n.knee[k]
