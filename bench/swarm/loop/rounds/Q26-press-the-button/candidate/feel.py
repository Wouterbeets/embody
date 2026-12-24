"""The finger looks for a small button by touch. Purpose: a touch that starts nothing says "the button is not here"; use that instead of aiming at the
same wrong place again.

    f = Feeler(eye_place, half)         eye_place(deep) -> (across, up, sigma) of the button if the front stands at `deep`, or None
    f.touched(across, up, deep)         the finger met something there and nothing started
    f.next() -> (across, up) | None     where to press next: the place most likely to cover the button; None: nothing worth it is left

All lengths in metres, in the fixture's own axes (across: + right when facing it, up, deep: + into it), in one fixed frame, so what was felt in one
attempt still counts in the next. No clock, no robot, no kitchen in here: test_feel.py runs it alone.
"""
import math

CELL = 0.004                    # grid of places the button's middle may be
WIDE, HIGH = 0.075, 0.03        # how far from the eye's place it may be, across and up
SIGMA_UP = 0.007                # the eye's own error in height, one sigma
DOUBT = 0.15                    # share of belief spread evenly to both sides at the eye's height: its errors are sideways, and it may have picked another button
PAD = (0.002, 0.002)            # a fingertip covers this much beyond the button's edge, across and up
MISSED = 0.05                   # chance that a touch on the button did not start it (touch places are only good to some mm)
PROUD = 0.02                    # a touch this much before the deepest one met a handle, not the front


class Feeler:
    # half: the button, half its width and height; 10 to 19 by 6 to 10 mm in fifteen kitchens, and assuming a large one leaves gaps between touches
    def __init__(self, eye_place, half=(0.011, 0.006)):
        self.eye_place, self.half, self.touches, self.deep = eye_place, half, [], None

    def touched(self, across, up, deep):
        self.touches.append((across, up, deep))
        self.deep = max(d for _, _, d in self.touches)

    def next(self):
        eye = self.eye_place(self.deep)
        if eye is None:
            return None
        a0, u0, sigma = eye
        n, k = round(WIDE / CELL), round(HIGH / CELL)
        w, h = self.half[0] + PAD[0], self.half[1] + PAD[1]
        belief = {}
        flat, peak = DOUBT / (2 * WIDE), (1 - DOUBT) / (sigma * math.sqrt(2 * math.pi))
        felt = [(a, u) for a, u, d in self.touches if d > self.deep - PROUD]
        for i in range(-n, n + 1):
            for j in range(-k, k + 1):
                a, u = i * CELL, j * CELL
                p = (peak * math.exp(-0.5 * (a / sigma) ** 2) + flat) * math.exp(-0.5 * (u / SIGMA_UP) ** 2)
                for x, y in felt:
                    if abs(a0 + a - x) < w and abs(u0 + u - y) < h:
                        p *= MISSED
                belief[i, j] = p
        ri, rj = int(w / CELL), int(h / CELL)
        best, most = None, 0.0
        row = {(i, j): sum(belief.get((i + x, j), 0.0) for x in range(-ri, ri + 1)) for i, j in belief}
        for i in range(-n, n + 1):
            for j in range(-k, k + 1):
                s = sum(row.get((i, j + y), 0.0) for y in range(-rj, rj + 1))
                s -= 1e-6 * (abs(i) + abs(j))               # of equals the nearest
                if s > most:
                    best, most = (a0 + i * CELL, u0 + j * CELL), s
        return best
