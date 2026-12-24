"""Do the kit and the fast loop agree on a body? kit.py SEARCH.json BODY_DIR   (BODY_DIR must come from export.py on the same file)"""
import sys

import fast
import look

trials = [("ice", 4001), ("ice", 4004), ("payload", 3002), ("weak_knee", 1003), ("imu_bias", 5002), ("shove", 2001)]
quick = fast.run(look.load(sys.argv[1]), trials)[0]
for t, q in zip(trials, quick):
    k = fast.late.run(sys.argv[2], *t)
    same = abs(k["score"] - q[fast.SCORE]) < 2e-4 and k["guards"]["falls"] == q[fast.FALLS]
    print(*t, "kit", k["score"], k["guards"]["falls"], "fast", round(q[fast.SCORE], 5), q[fast.FALLS], "same" if same else "DIFFERENT")
