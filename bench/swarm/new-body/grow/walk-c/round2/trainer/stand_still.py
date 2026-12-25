"""20 s of standing with no command: pelvis drift, joint speed, tick cost.  python stand_still.py BODY"""
import os, sys, time, numpy as np
b = os.path.abspath(sys.argv[1]); H = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [b, os.environ.get("G1_RIG", os.path.join(H, "../kit/rig"))]; os.chdir(b)
from g1_world import World
from servo import Servo
for yaw in (0, 1.5, 3.):
    w = World(); s = w.reset_stand(yaw); v = Servo(); P = []; J = []; C = []
    for t in range(11000):
        t0 = time.perf_counter(); c = v.tick(s); C.append(time.perf_counter() - t0); w.command(c); s = w.step()
        if t > 1000: P.append(w.d.qpos[:2].copy()); J.append(np.abs(w.d.qvel[w.va[:29]]).mean())
    P = np.array(P); print(f"net drift {np.linalg.norm(P[-1]-P[0])*100:.1f} cm, farthest {np.linalg.norm(P-P[0],axis=1).max()*100:.1f} cm, joint speed {np.mean(J):.3f} rad/s, tick mean {1e3*np.mean(C):.3f} ms p99 {1e3*np.quantile(C,.99):.2f}")
