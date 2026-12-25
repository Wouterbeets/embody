"""Describe every number of a walker: name, unit, value, and the range that still works.  ranges.py SEARCH.json OUT.md

One number moves at a time, to 2, 5 and 10 search steps either side; the others stay. A value "still works" when the mean over the same
trials loses no more than 0.02 and adds no more than 0.1 falls per 18 s trial, and so does every tried value between it and the walker's own.
"""
import sys

import numpy as np

import fast
from evolve import MIX

SAYS = {
    "gait": "VMAX m/s fastest walk asked for|T0 s time of one step|WID m distance between the footprints' lines|ZREF m height of the centre of mass|CX m how far before the ankle the body balances|LEAN rad forward lean of the trunk|VWEAK m/s fastest walk on a weak knee",
    "balance": "COP_K 1 how hard the pressure under the sole chases a drift|COP_BACK m furthest back the pressure may go|COP_FRONT m furthest forward|COP_SIDE m furthest sideways|TR_KP 1/s2 trunk upright, stiffness|TR_KD 1/s trunk upright, damping|YAW_KP 1/s2 heading, stiffness|YAW_KD 1/s heading, damping|Z_KP 1/s2 height, stiffness|Z_KD 1/s height, damping",
    "swing foot": "SW_KP 1/s2 path over the ground, stiffness|SW_KD 1/s path over the ground, damping|SWZ_KP 1/s2 height, stiffness|SWZ_KD 1/s height, damping|LIFT m how high it lifts|BOW m how far it swings outwards|BOW_TURN m s/rad more of that in a turn|DROP m how far below the ground it aims|FT_KP 1/s2 sole level, stiffness|FT_KD 1/s sole level, damping|FYAW_KP 1/s2 foot heading, stiffness|FYAW_KD 1/s foot heading, damping",
    "what matters most to the solver": "W_TRUNK 1 trunk upright|W_TRUNK_EM 1 less of that in an emergency|W_Z 1 height|W_SW 1 swing foot over the ground|W_SW_EM 1 more of that in an emergency|W_COP 1 pressure where balance wants it|W_SWROT 1 sole level|W_SWZ0 1 swing height, early|W_SWZ1 1 swing height, late|W_FOOT 1 stance foot stays put|FOOT_KD 1/s stance foot, damping|W_YAW 1 heading|REG_Q 1 small accelerations|REG_F 1 small forces",
    "the sole it believes in": "TOE m ankle to toe|HEEL m ankle to heel|HALF m half the width|MU 1 friction it counts on",
    "pace and turns": "ST_BASE 1 share of the pace when facing the goal, before the cap of 1|ST_ANGLE 1/rad less pace per radian off the goal|ST_LEAST 1 least share of the pace|TURN_MAX rad/s fastest turn|TURN_LAT m/s2 sideways acceleration allowed in a turn|TURN_K 1/s turn rate per radian off the goal|TURN_ACC rad/s2 how fast the turn rate changes|V_ACC m/s2 how fast the pace changes|CATCH s after this long on one waypoint it slows down to stop circling it (0 = never)",
    "where the foot goes": "STEP_FIX 1 share of a landing error learned per step|STEP_FILT 1 share of a new target taken per tick|LAT_MIN m feet at least this far apart|QUICK_LONG 1/m quicker step per metre beyond LONG|QUICK_WIDE 1/m quicker step per metre beyond WIDE|LONG m from here a step is long|WIDE m from here a step is wide|SINK_K 1 lower hips per metre beyond SINK_FROM|SINK_FROM m from this step length the hips sink|SINK_MAX m most they sink|REACH m length of a leg that still reaches|REACH_MAX m longest step",
    "emergency": "EM_FROM m drift from the plan where it starts|EM_OVER m further drift until it is full|SLOW_V 1 less pace while it lasts|SLOW_TURN 1 less turning while it lasts|KNEE_AT rad knee kept bent by at least this|TOUCH 1 share of the step after which contact means landed",
    "ice reflex": "SLIP_AT m/s a loaded sole this fast is slipping|SLIP_UP 1/m how fast the belief in ice grows|SLIP_DOWN 1/s how fast it fades|ICE_MU 1 friction counted on, on ice|ICE_V 1 share of the pace, on ice|ICE_T 1 step time, as a share|ICE_WID 1 step width, as a share",
    "delay it expects": "AGE ticks age of what it sees (2 ms each)|TAU ms time constant of the motors|AHEAD 1 how much of TAU to look ahead|FORCE 1 share of TAU made up for by asking for more torque",
}


def main():
    p = fast.load(sys.argv[1])
    trials = [(MIX[i % 5], 800000 + i) for i in range(10)]
    ids = [i for i in range(fast.NP) if fast.STEP[i] > 0]
    offs = (-10, -5, -2, 2, 5, 10)
    rows, tags = [p], [None]
    for i in ids:
        for o in offs:
            v = p[i] + o * fast.STEP[i]
            if v <= 0 and fast.NAMES[i] not in ("LEAN", "FORCE", "CX"):
                continue
            q = p.copy()
            q[i] = v
            rows.append(q), tags.append((i, o))
    print(len(rows), "variants", flush=True)
    r = fast.run(np.array(rows), trials, mode=1, seconds=18, maxfalls=3)
    s, f = r[..., fast.SCORE].mean(1), r[..., fast.FALLS].mean(1)
    fine = {t: s[k] >= s[0] - .02 and f[k] <= f[0] + .1 for k, t in enumerate(tags) if t}
    out = ["# The numbers of this walker", "", "Written by `tools/ranges.py`. " + " ".join(__doc__.split("\n\n")[1].split()), "",
           "A range that ends in `+` or `-` was still working at the last value tried. Only 10 trials stand behind each value, so one unlucky trial can cut a range short: a wide range is good evidence, a narrow one is a reason to test before changing that number. Where both ends equal the value, 2 steps either way already failed.", ""]
    for part, says in SAYS.items():
        out += [f"## {part[0].upper()}{part[1:]}", "", "| name | what it is | unit | value | still works from | to |", "|---|---|---|---|---|---|"]
        for line in says.split("|"):
            name, unit, what = line.split(" ", 2) if not line.startswith(("BOW_TURN",)) else ("BOW_TURN", "m s/rad", line.split(" ", 3)[3])
            i, ends = fast.NAMES.index(name), []
            for side in ((-2, -5, -10), (2, 5, 10)):
                last, n = p[i], 0
                tried = [o for o in side if (i, o) in fine]
                for o in tried:
                    if not fine[i, o]:
                        break
                    last, n = p[i] + o * fast.STEP[i], n + 1
                ends.append(f"{last:.3g}" + (("-" if side[0] < 0 else "+") if n == len(tried) else ""))
            out.append(f"| {name} | {what} | {'none' if unit == '1' else unit} | {p[i]:.4g} | {ends[0]} | {ends[1]} |")
        out.append("")
    open(sys.argv[2], "w").write("\n".join(out))


if __name__ == "__main__":
    main()
