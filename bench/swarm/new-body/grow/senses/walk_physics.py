"""Bench only: the same tours, but walked for real: walk-a's policy in the kit's judged world (full contact physics, slipping feet, impacts).

    python walk_physics.py --seeds 0-3 --body DIR [--closed]     -> OUT/tour_<seed>.npz, read by bench.py with TOURS=OUT
--closed: the walking policy and the steering are fed where.py's estimate in place of the simulator's truth (pelvis and foot places).
"""
import argparse
import math
import os
import sys
import tempfile
from multiprocessing import Pool

import mujoco
import numpy as np

import motion as mo
from kin import LINK, quat_mat
from where import Where

RIG = os.environ.get("RIG", "/mnt/project-files/swarm/new-body/kit/rig")
SECONDS, WARM = 60.0, 500


def run(job):
    seed, body, out, closed = job
    os.environ["G1_SPEC"] = RIG + "/spec.json"
    sys.path[:0] = [RIG, body]
    import g1_senses
    from g1_world import World, build_model
    from servo import Servo
    m0, scene, low = mo.world(seed)
    solid = mo.furniture(m0)
    N, S, W, E = (solid[k] for k in "nswe")
    boxes = solid["boxes"] + [(np.array(a, float), np.array(b, float)) for a, b in (((W, N, 0), (E, N + .1, 2.5)), ((W, S - .1, 0), (E, S, 2.5)), ((W - .1, S, 0), (W, N, 2.5)), ((E, S, 0), (E + .1, N, 2.5)))]
    w = World(build_model([(*((lo + hi) / 2), *((hi - lo) / 2)) for lo, hi in boxes]))
    pts, r = mo.tour(seed, m0, scene, low)
    s = w.reset_stand(math.pi / 2, scene["spawn"])
    folder = tempfile.TemporaryDirectory(dir="/dev/shm")
    rig = g1_senses.SenseRig(w.m, w.d, ("lidar", "imu"), seed, folder.name)
    sv, eye, n = Servo(), Where(), int(SECONDS / .002) + WARM
    log = {k: np.zeros((n, c), np.float32) for k, c in (("q", 43), ("dq", 43), ("fn", 2), ("gyro", 3), ("acc", 3), ("quat", 4))}
    truth, ring, frames, ticks, k, rest = np.zeros((n, 10)), [], [], [], 1, 0
    home, est, gone, worst = np.array([*scene["spawn"], 0.0]), None, 0.0, 0.0
    for i in range(n):
        p, yaw = np.array(s["body"]["pelvis_pos"]), None
        R = quat_mat(s["body"]["pelvis_quat"])
        if closed and est is not None:                     # nothing from the simulator but joints, foot loads and senses
            Rl, pl = est["links"]
            R, p = est["R"], est["pos"] + home
            b = s["body"]
            b["pelvis_pos"], b["pelvis_quat"], b["pelvis_vel"], b["pelvis_angvel"] = p.tolist(), est["quat"], est["vel"].tolist(), rig.now["imu"]["gyro"]
            b["l_foot"], b["r_foot"] = ((R @ pl[LINK[f"{x}_ankle_roll_link"]] + p).tolist() for x in ("left", "right"))
        yaw = math.atan2(R[1, 0], R[0, 0])
        vel = (0.0, 0.0, 0.0)
        if i > WARM and rest <= 0:
            goal, face = pts[k]
            d = goal - p[:2]
            far = np.linalg.norm(d)
            want = math.atan2(d[1], d[0]) if far > 0.35 or face is None else face
            err = (want - yaw + math.pi) % (2 * math.pi) - math.pi
            if far < 0.12 and (face is None or abs(err) < 0.15):
                k, rest = k + 1, int(r.choice([0, 300, 900]))
            else:
                speed = 0.0 if abs(err) > 0.7 and far > 0.35 else min(0.5, 1.2 * far)
                c, q = math.cos(yaw), math.sin(yaw)
                u = d / max(far, 1e-6) * speed
                vel = (float(c * u[0] + q * u[1]), float(np.clip(c * u[1] - q * u[0], -.3, .3)), float(np.clip(1.5 * err, -.8, .8)) if far > 0.12 or face is not None else 0.0)
        rest -= 1
        s["goal"] = {"vel": list(vel)}
        c = sv.tick(s)
        if c:
            w.command(c)
        s = w.step()
        t = s["tick"]
        s["senses"] = rig.step(t)
        im, b = s["senses"]["imu"], s["body"]
        log["q"][i], log["dq"][i], log["fn"][i] = s["motors"]["q"], s["motors"]["dq"], b["foot_fn"]
        log["gyro"][i], log["acc"][i], log["quat"][i] = im["gyro"], im["acc"], im["quat"]
        truth[i] = *w.d.qpos[:7], *w.d.qvel[:3]
        if "lidar" in rig.frames and (not ticks or rig.frames["lidar"][0] != ticks[-1]):
            ticks.append(rig.frames["lidar"][0])
            frames.append(rig.frames["lidar"][1])
        if t % 50 == 0:
            ring.append(w.ring)
        if closed:
            import kin
            o = eye.tick({"tick": t, "senses": s["senses"], "motors": s["motors"], "body": {"foot_fn": b["foot_fn"]}})
            est = {**o, "links": kin.links(s["motors"]["q"])}
            worst = max(worst, float(np.linalg.norm(o["pos"][:2] + home[:2] - truth[i, :2])))
        if i:
            gone += float(np.linalg.norm(truth[i, :2] - truth[i - 1, :2]))
        if b["fallen"]:
            break
    i += 1
    np.savez(f"{out}/tour_{seed}.npz", **{a: v[:i] for a, v in log.items()}, truth=truth[:i], ring=np.array(ring), lidar=np.concatenate(frames), lidar_n=np.array([len(f) for f in frames]), lidar_tick=np.array(ticks),
             n0=WARM, low=np.array(low).reshape(-1, 2, 3), boxes=np.array(solid["boxes"]), names=np.array(solid["names"]), walls=np.array([N, S, W, E]), front=scene["front"], sink=np.array(scene["sink"]), top=mo.pk.TOP)
    return f"seed {seed}: {i * .002:.0f} s, {gone:.1f} m, {k} waypoints, {'FELL' if b['fallen'] else 'stood throughout'}" + (f", walked on the estimate, which was at most {worst * 100:.1f} cm off" if closed else "")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", default="0-3")
    ap.add_argument("--body", required=True)
    ap.add_argument("--out", default="/dev/shm/walked")
    ap.add_argument("--closed", action="store_true")
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    with Pool(4) as pool:
        for x in pool.imap(run, [(s, os.path.abspath(a.body), a.out, a.closed) for s in mo.seeds(a.seeds)]):
            print(x, flush=True)
