"""Falls and score of Q06's body and this candidate on many full 22 s episodes in the fast loop.   many_falls.py FIRST COUNT"""
import sys

import fast
from fast import CHAMPION, FAMILIES, Net, Pool, Rules
from select_getup import table

body = fast.HERE.parent / "candidate"
wait = Rules(early=4, wait=150, up_z=.5, up_cos=.75, catch_ticks=500)
bank = fast.bank(FAMILIES, range(int(sys.argv[1]), int(sys.argv[1]) + int(sys.argv[2])))
out = table(Pool(), bank, {"q06": (Net(CHAMPION, "getup_policy").struct(), fast.WALK, fast.CHAMPION_RULES),
                           "q14": (Net(body, "getup_policy").struct(), Net(body).struct(), wait)}, full=True)
for k, (_, x) in out.items():
    print(k, "trials with a fall", int((x["falls"] > 0).sum()), "first stand after 5 s or never", int((x["stand_s"] > 5).sum()), "of", len(bank))
