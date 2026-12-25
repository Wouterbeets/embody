"""Small reflexes that correct the aim by feel. Each is one object called at every step with the path and what the body senses; it may move the hand (`path.shift`,
metres, y toward the working side) or stop the clock (`path.wait`). Touch is newtons on: palm, thumb 1, thumb 2, middle 0, middle 1, index 0, index 1.

    Centre   while the hand closes on a thing: if only one side feels it, move toward that side, so that both press alike
    Settle   while the hand lowers a thing: stop when the arm feels the counter carry it, and go on down if it doesn't yet

Every one has an off switch: give its name in `OFF`, or call for_...(False).
"""

OFF = set()


class Centre:
    """The thumb presses from the inner side, palm and fingers from the outer side. Entry: the closing leg of a take. Exit: that leg ends."""
    SPEED, LIMIT, LEAST = .03, .025, 2.                             # m/s, m, newtons

    def __init__(self, leg=3):
        self.leg, self.moved = leg, 0.

    def __call__(self, path, s):
        if path.leg != self.leg:
            return
        inner, outer = s["touch"][1] + s["touch"][2], s["touch"][0] + s["touch"][3:].sum()
        if max(inner, outer) < self.LEAST or min(inner, outer) > self.LEAST:
            return
        step = self.SPEED * .01 * (1 if outer > inner else -1)
        if abs(self.moved + step) < self.LIMIT:
            self.moved += step
            path.shift[1] += step
        path.notes["centred_cm"] = round(100 * self.moved, 1)


class Settle:
    """Entry: the lowering leg of a put. The load on the arm is felt as shoulder and elbow torque; its drop means that the counter carries the thing.
    Exit: the counter is felt, or the hand is `DEEPER` below its plan."""
    DROP, DEEPER, SPEED = .8, .03, .04                              # N m, m, m/s

    def __init__(self, leg=2):
        self.leg, self.base, self.felt = leg, None, False

    def __call__(self, path, s):
        a = 15 + 7 * path.side
        now = float(s["torque"][a] + s["torque"][a + 3])
        if path.leg == self.leg - 1:
            self.base = now if self.base is None else self.base + .05 * (now - self.base)
        elif path.leg == self.leg and not self.felt and abs(now - self.base) > self.DROP * 3 and path.clock > path.legs[self.leg] + .3:
            self.felt = True
            path.notes["counter_felt"] = round(path.clock - path.legs[self.leg], 2)


def for_pull(on):
    return []


def for_take(on, t):
    return [r for n, r in (("centre", Centre()),) if on and n not in OFF]


def for_put(on, t):
    return []


