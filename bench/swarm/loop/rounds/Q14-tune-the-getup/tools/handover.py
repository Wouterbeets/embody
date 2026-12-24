"""When should walking take over? Rules around a get-up network, on unseen get-ups.   handover.py FIRST COUNT GETUP_FOLDER WALK_FOLDER [NAME ...]"""
import sys

import fast
from fast import FAMILIES, Net, Pool, Rules
from select_getup import table

EARLY = dict(up_z=.5, up_cos=.75, catch_ticks=500)
PUSH = dict(push_at=300, push=.5, push_max=.5)
RULES = {
    "calm": Rules(),
    "calm+push": Rules(**PUSH),
    "early": Rules(early=1, **EARLY),
    "early+push": Rules(early=1, **EARLY, **PUSH),
    "slide .1": Rules(early=2, slip_on=.1, **EARLY),
    "slide .2": Rules(early=2, slip_on=.2, **EARLY),
    "slide .3": Rules(early=2, slip_on=.3, **EARLY),
    "unstuck .5": Rules(early=3, stuck_max=250, **EARLY),
    "unstuck 1": Rules(early=3, stuck_max=500, **EARLY),
    **{f"wait {t}": Rules(early=4, wait=int(500 * t), **EARLY) for t in (.2, .3, .4, .7)},
    **{f"tips {x}": Rules(early=5, drop=x, **EARLY) for x in (.01, .02, .04, .08)},
    "higher": Rules(early=1, up_z=.62, up_cos=.85, catch_ticks=500),
}

if __name__ == "__main__":
    first, count, folder, walk, names = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3], Net(sys.argv[4]).struct(), sys.argv[5:] or list(RULES)
    up = Net(folder, "getup_policy").struct()
    table(Pool(), fast.bank(FAMILIES, range(first, first + count)), {k: (up, walk, RULES[k]) for k in names})
