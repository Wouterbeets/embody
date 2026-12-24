"""How slippery may the ice be? ice.py BODY.json|champion ...   Ice trials at fixed frictions, with the drawn delays (after "/": without any)."""
import sys

import numpy as np

import fast
import look

FRICTION = .25, .35, .45, .55, .65, .8, 1.
trials = [("ice", 730000 + s) for s in range(12)]
bodies = [look.load(b) for b in sys.argv[1:]]
rows = []
for f in FRICTION:
    for d in (None, (0., 0)):
        fast.trial.cache_clear()
        for t in trials:
            fast.trial(*t, 1., d).ev[0][0] = f          # the cached trial is the one that is played
        rows.append(fast.run(bodies, trials, 1, delays=d))
print("friction      " + "".join(f"{f:>14}" for f in FRICTION))
for i, b in enumerate(sys.argv[1:]):
    for name, c in (("score", fast.SCORE), ("falls", fast.FALLS)):
        print(f"{b.split('/')[-1][:12]:12s} {name}" + "".join(f"{rows[2 * k][i, :, c].mean():7.2f}/{rows[2 * k + 1][i, :, c].mean():<6.2f}" for k in range(len(FRICTION))))
