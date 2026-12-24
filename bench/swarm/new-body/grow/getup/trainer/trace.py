"""Follow one front trial of the bench: python trace.py BODY GAP SHIFT"""
import sys, os; os.environ["OMP_NUM_THREADS"] = "1"; sys.path.insert(0, "../kit/rig"); sys.path.insert(0, os.path.abspath(sys.argv[1]))
import mujoco, numpy as np
from g1_world import World, build_model; from servo import Servo
g, sh = float(sys.argv[2]), float(sys.argv[3])
w = World(build_model([(g + .3, sh * 3, .45, .3, 1.2, .45)] if g < 5 else ())); s = w.reset_floor(); sv = Servo(); wr = np.zeros(6)
for t in range(2400):
    s = w.step() if t == 0 else s
    w.command(sv.tick(s)); s = w.step(); b = s["body"]
    if t % 100 == 0 or (w.falls and t % 50 == 0 and not hasattr(w, "f")):
        c = {}
        for i in range(w.d.ncon):
            n = tuple(sorted(w.m.body(w.m.geom_bodyid[x]).name.replace("robot0_", "").replace("gripper0_", "") + ("*" if (w.m.geom(x).name or "").startswith("box") else "") for x in (w.d.contact[i].geom1, w.d.contact[i].geom2)))
            if n[0] == "world" and "ankle_roll" in n[1] : continue
            if n[1] == "world" and "ankle_roll" in n[0] : continue
            mujoco.mj_contactForce(w.m, w.d, i, wr); c[n] = round(c.get(n, 0) + wr[0])
        q = np.array(s["motors"]["q"])
        print("%.2fs x %.2f y %.2f z %.2f up %.2f feet %s lf %s rf %s v %s falls %d" % (t / 500, *b["pelvis_pos"], b["upright"], b["foot_fn"], b["l_foot"], b["r_foot"], b["pelvis_vel"], w.falls), c)
    if w.falls and not hasattr(w, "f"): w.f = 1; print("FALL at", t / 500)
