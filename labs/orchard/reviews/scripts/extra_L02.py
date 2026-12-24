"""Where does C stop winning? Drift and body errors scaled together. usage: extra_L02.py KIT"""
import sys, statistics as st
K = sys.argv[1]; sys.path[:0] = [K + "/studies", K + "/public"]
import L02 as L
for f in (.6, .7, .8, .9):
    k = {x: L.KNOBS[x] * f for x in ("drift", "sway", "cam_rot", "cam_pos", "joint")}
    v = [[L.evaluate(m, r, s, 48, k)["score"] for m in ("base", "C")] for r in L.REGIMES for s in (31337001, 31337002, 31337003, 31337004)]
    print("scale", f, "base %.3f" % st.mean(a for a, _ in v), "C gain %+.3f" % st.mean(b - a for a, b in v), flush=True)
