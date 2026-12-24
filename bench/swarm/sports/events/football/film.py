"""Draw what play.py --film recorded:  python film.py kick.npz [more.npz ...] out.mp4   or   python film.py kick.npz out.png --at 40 60 80"""
import argparse
import multiprocessing as mp
import os

os.environ.setdefault("MUJOCO_GL", "osmesa")
import mujoco
import numpy as np

from pitch import build

R = {}


def draw(job):
    kind, pose, view, size = job
    if kind not in R:
        m = build(robots=(("", (0, 0, 0), 0.0),) + ((("k_", (0, 0, 0), 0.0),) if kind == "two" else ()), draw=True)
        R[kind] = m, mujoco.MjData(m), mujoco.Renderer(m, size[1], size[0]), mujoco.MjvCamera()
    m, d, r, cam = R[kind]
    d.qpos[:] = pose
    mujoco.mj_kinematics(m, d); mujoco.mj_comPos(m, d); mujoco.mj_camlight(m, d)
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = view[:3], *view[3:]
    r.update_scene(d, cam)
    return r.render()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("files", nargs="+"); ap.add_argument("--at", type=int, nargs="*"); ap.add_argument("--size", default="960x540")
    ap.add_argument("--cores", type=int, default=os.cpu_count()); ap.add_argument("--every", type=int, default=1); ap.add_argument("--fps", type=int, default=25)
    a = ap.parse_args()
    *src, out = a.files
    size, jobs = tuple(map(int, a.size.split("x"))), []
    for f in src:
        z = np.load(f)
        pick = a.at if a.at else range(0, len(z["pose"]), a.every)
        jobs += [(str(z["kind"]), z["pose"][i], z["view"][i], size) for i in pick if i < len(z["pose"])]
    import imageio
    with mp.get_context("spawn").Pool(a.cores) as pool:
        frames = pool.imap(draw, jobs, chunksize=4)
        if out.endswith(".png"):
            imageio.imwrite(out, np.concatenate(list(frames), 1))
        else:
            with imageio.get_writer(out, fps=a.fps, macro_block_size=1, quality=7) as w:
                for x in frames:
                    w.append_data(x)


if __name__ == "__main__":
    main()
