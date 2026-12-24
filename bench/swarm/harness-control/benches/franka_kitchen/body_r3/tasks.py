"""Strategies: task/variant -> list of stages. A stage is a hand goal; it ends on arrival (tol) or on its own test."""
import numpy as np
from arm import rot
V = np.array
UP = V([0, 0, 1.])

def S(p, z=(0, 1, 0), y=(1, 0, 0), grip=-1, v=.07, tol=.03, hold=0, end=None, free=None, max=40, rel=False, wr=.3):
    return dict(p=p, z=z, y=y, grip=grip, v=v, tol=tol, hold=hold, end=end, free=free, max=max, rel=rel, wr=wr)

done = lambda k: (lambda s: s["done_" + k])
ach = lambda s, t, i=0: s["task"]["achieved"][t][i]

def arc(site, hinge, task, i, lead, r0):
    """Handle position `lead` rad ahead of the measured door angle, around a vertical hinge."""
    def p(s):
        a = ach(s, task, i) + lead; c, n = np.cos(a), np.sin(a)
        return V([hinge[0] + c * r0[0] - n * r0[1], hinge[1] + n * r0[0] + c * r0[1], r0[2]])
    return p

MW, KN2, KN4, LT, SL, HG = V([-.642, .493, 1.792]), V([-.256, .64, 2.226]), V([-.256, .64, 2.340]), V([-.374, .62, 2.28]), V([-.108, .607, 2.6]), V([-.526, .583, 2.6])
MWH, HGH = V([-1.1276, .4549]), V([-.224, .71])
r_mw = V([MW[0] - MWH[0], MW[1] - MWH[1], 1.80]); r_hg = V([HG[0] - HGH[0], HG[1] - HGH[1], 2.56])

def turn(K, t, along=.036, push=.05):
    """Fingertip beside the knob bar, pressed square onto it: the knob is a damper, so speed = force x lever arm."""
    def p(s):
        a = -ach(s, t); c, n = np.cos(a), np.sin(a)
        return K + V([along * n - .027 * c + push * c, .0, along * c + .027 * n - push * n])
    return p

def knob(K, t):
    return [S(K + V([-.055, -.09, .032]), tol=.04), S(K + V([-.048, -.010, .032]), v=.05, tol=.02),
            S(turn(K, t), v=.05, end=lambda s: ach(s, t) < -.72, max=30), S(V([-.02, -.07, .0]), rel=True, tol=.045)]

LOW = (0, .8, -.25)
STRATEGIES = {
    "microwave/grasp": [
        S(MW + V([0, -.10, .0]), z=(-.2, 1, 0), grip=1, tol=.02), S(MW + V([0, .005, 0]), z=(-.2, 1, 0), grip=1, v=.05, tol=.02),
        S(MW + V([0, .005, 0]), z=(-.2, 1, 0), grip=-1, hold=3),
        S(arc(MW, MWH, "microwave", 0, -.33, r_mw), z=(-.2, 1, 0), grip=-1, end=lambda s: ach(s, "microwave") < -.56, free=UP, max=40),
        S(V([.02, -.08, 0]), z=(-.2, 1, 0), grip=1, rel=True, tol=.05)],
    "kettle/push": [S(V([-.285, .13, 1.69]), z=LOW, tol=.045), S(V([-.285, .45, 1.67]), z=LOW, v=.065, end=lambda s: ach(s, "kettle", 1) > .52),
                    S(V([0, -.10, .0]), z=LOW, rel=True, tol=.05)],
    "bottom_burner/tip": knob(KN2, "bottom burner"),
    "top_burner/tip": knob(KN4, "top burner"),
    "light_switch/swipe": [S(LT + V([.066, -.09, .004]), y=UP, tol=.03), S(LT + V([.062, .012, .004]), y=UP, v=.05, tol=.015),
                           S(LT + V([-.14, .012, .004]), y=UP, v=.06, end=lambda s: ach(s, "light switch") < -.55, max=20), S(V([0, -.07, 0]), y=UP, rel=True, tol=.045)],
    "slide_cabinet/push": [S(SL + V([-.07, -.09, 0]), y=UP, tol=.05), S(SL + V([-.065, .0, 0]), y=UP, v=.06, tol=.03),
                           S(SL + V([.12, .0, 0]), y=UP, v=.065, end=lambda s: ach(s, "slide cabinet") > .09, max=25), S(V([-.03, -.08, 0]), y=UP, rel=True, tol=.045)],
    "hinge_cabinet/grasp": [
        S(HG + V([0, -.10, -.04]), grip=1, tol=.02), S(HG + V([.006, .005, -.04]), grip=1, v=.03, tol=.02), S(HG + V([0, .005, -.04]), grip=-1, hold=3),
        S(arc(HG, HGH, "hinge cabinet", 1, .38, r_hg), v=.08, grip=-1, end=lambda s: ach(s, "hinge cabinet", 1) > 1.25, free=UP, max=60), S(V([0, -.05, 0]), grip=1, rel=True, tol=.05)],
}

# ---- rival strategies for the same tasks (offered only when config.json asks for rivals) ----
def twist(K, t):
    def yv(s):
        a = -ach(s, t) + .35; return (np.cos(a), 0, -np.sin(a))
    return [S(K + V([0, -.10, 0]), grip=1, tol=.03), S(K + V([0, -.012, 0]), grip=1, v=.04, tol=.015), S(K + V([0, -.012, 0]), grip=-1, hold=3, tol=.02),
            S(K + V([0, -.012, 0]), y=yv, grip=-1, end=lambda s: ach(s, t) < -.72, max=30), S(V([0, -.07, 0]), grip=1, rel=True, tol=.045)]

RIVALS = {
    "bottom_burner/twist": twist(KN2, "bottom burner"), "top_burner/twist": twist(KN4, "top burner"),
    "kettle/handle": [S(V([-.27, .22, 1.87]), tol=.04), S(V([-.27, .60, 1.87]), v=.05, end=lambda s: ach(s, "kettle", 1) > .54), S(V([0, -.12, 0]), rel=True, tol=.05)],
    "microwave/hook": [S(MW + V([.06, -.08, 0]), y=UP, tol=.03), S(MW + V([.055, .035, 0]), y=UP, v=.04, tol=.02), S(MW + V([.0, .040, 0]), y=UP, v=.03, tol=.02, max=12),
                       S(MW + V([-.1, -.34, 0]), y=UP, v=.05, end=lambda s: ach(s, "microwave") < -.56, max=25), S(V([.03, -.07, 0]), y=UP, rel=True, tol=.05)],
}
ALL = {**STRATEGIES, **RIVALS}
