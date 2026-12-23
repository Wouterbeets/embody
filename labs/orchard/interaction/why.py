"""Exploratory, after the result: what lets the fused clock work during a late look? Scratch worlds, swaying waist, constant delay.

Usage: python3 -I -B why.py KIT BLOCKS
Error is |assigned - true capture time| of the 6 placed frames only: the late ones, or the 6 newest early ones.
"""
import os
import sys
from types import SimpleNamespace

sys.path[:0] = [sys.argv[1] + "/public", os.path.dirname(os.path.abspath(__file__))]
import interaction as I  # noqa: E402


class NoArm(I.FusedClock):
    def when(self, m, *rest):
        return super().when(dict(m, tip=None), *rest)


class NoMarks(I.FusedClock):
    def when(self, m, *rest):
        return super().when(dict(m, marks=[]), *rest)


class Told(I.FusedClock):
    """The clock search alone is handed the true camera pose and joint offsets; the filter is not."""

    def when(self, m, now, log, belief, marks):
        w = self.world
        truth = SimpleNamespace(x=[0.0] * 3 + w.rot + w.shift + w.joint)
        truth.tip_offset = lambda j: I.Belief.tip_offset(truth, j)
        return super().when(m, now, log, truth, marks)


rows, n = {}, int(sys.argv[2])
for look in (I.EarlyLook, I.LateLook):
    for clock in (I.ArrivalClock, I.FusedClock, NoArm, NoMarks, Told):
        blocks, errors = [], []
        for b in range(n):
            total = 0.0
            for s in I.world_seeds(f"why-{b}", 48):
                w = I.World("swaying waist", s)
                p = I.Policy(look, clock)
                p.clock.world = w
                truth = {f["arrival"]: f["t"] for f in w.frames}
                real, got = p.clock.when, []

                def when(m, *rest):
                    out = real(m, *rest)
                    got.append(abs(out[0] - truth[m["arrival"]]))
                    return out
                p.clock.when = when
                total += I.episode(p, w)["value"]
                errors += got[2:]
            blocks.append(total / 48)
        rows[look, clock] = blocks
        base = rows[look, I.ArrivalClock]
        d = [x - y for x, y in zip(blocks, base)]
        m = sum(d) / n
        se = (sum((x - m) ** 2 for x in d) / (n - 1) / n) ** 0.5
        print(f"{look.__name__:9} {clock.__name__:13} clock error {1000 * sum(errors) / len(errors):5.1f} ms   score {sum(blocks) / n:.3f}   minus arrival {m:+.3f} (se {se:.3f})", flush=True)
