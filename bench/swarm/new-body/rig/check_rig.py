"""Do the training model and the judged world agree over the first moments of the same motion?"""
import numpy as np
from g1_world import World, Q_INIT, KP0, KD0
from batch import Batch, SENSORS, train_model
b = Batch(8, threads=2)
names = [b.m.joint(i).name for i in range(1, b.m.njnt)]
from g1_world import SPEC
assert names == [j["name"] for j in SPEC["joints"][:29]], "joint order"
for pose in ("stand", "supine"):
    w = World(); s = w.reset_stand() if pose == "stand" else w.reset_floor()
    q0 = np.r_[w.d.qpos[:7], w.d.qpos[w.qa[:29]]]
    for i in range(8): b.set_state(i, q0)
    for k in range(26):
        t = Q_INIT.copy(); t[3] += .1 * np.sin(k / 4); t[18] += .3 * np.sin(k / 3)
        if k % 5 == 0:
            s = w.observe()
            print(pose, k, "world z %.3f up %.3f feet %s" % (s["body"]["pelvis_pos"][2], s["body"]["upright"], s["body"]["foot_fn"]),
                  "| batch z %.3f feet %.0f %.0f" % (b.qpos[0, 2], b.sensor[0, SENSORS["ltouch"]], b.sensor[0, SENSORS["rtouch"]]),
                  "| joint gap max %.3f" % np.abs(b.qpos[0, 7:] - w.d.qpos[w.qa[:29]]).max())
        w.command(dict(q=t, kp=KP0, kd=KD0, tau=np.zeros(43)))
        for _ in range(10): w.step()
        b.step(np.tile(t[:29], (8, 1)))
