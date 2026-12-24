"""Film one outing with captions: `python film.py SEED OUT.mp4 [--shove] [--request TEXT] [--place ball|track]`"""
import argparse
import os
import subprocess

os.environ["MUJOCO_GL"] = "osmesa"
import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import outing
from lean import TICK
from pitch import build

W, H, FPS = 960, 540, 25
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"
NAMES = {"penalty-kick": "the kick", "get-up": "getting up", "sprint": "the sprint"}


def caption(e):
    n = NAMES.get(e.get("skill"), e.get("skill"))
    return {"ordered": f"Fetching {n} from the registry", "installed": f"{n.capitalize() if n else ''} is installed", "fell": "Shoved over. It cannot get up yet",
            "up again": "Up again, and on its way", "removed": f"{n} does not work: taken out", "refused": f"{n} refused by the checks",
            "try": "It works" if e.get("kept") else "Missed. Another try"}.get(e["what"])


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("seed", type=int); ap.add_argument("out"); ap.add_argument("--shove", action="store_true")
    ap.add_argument("--request", default="Can you score a goal for me?"); ap.add_argument("--place", default="ball")
    a = ap.parse_args()
    o = outing.Outing(a.seed, a.request, place=a.place, shove=a.shove)
    poses, step = [], o.b.step
    def keep(q):
        step(q)
        if o.b.t % 2 == 0:
            poses.append(o.b.d.qpos.copy())
    o.b.step = keep
    r = o.run()
    print({k: r[k] for k in ("asked", "tries", "falls", "installed", "end_s")})
    m = build(draw=True)
    d, cam, big, small = mujoco.MjData(m), mujoco.MjvCamera(), ImageFont.truetype(FONT, 26), ImageFont.truetype(FONT, 18)
    ren = mujoco.Renderer(m, H, W)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "23", "-movflags", "+faststart", a.out], stdin=subprocess.PIPE)
    says, look = [(e["t"], caption(e)) for e in r["log"] if caption(e)], None
    for n, q in enumerate(poses):
        t = (n + 1) * 2 * TICK
        d.qpos[:] = q
        mujoco.mj_kinematics(m, d); mujoco.mj_camlight(m, d)
        want = np.array([q[0] + 0.8, q[1] * 0.5, 0.7])
        look = want if look is None else look + 0.1 * (want - look)
        cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = look, 5.0, 60, -12
        ren.update_scene(d, cam)
        im = Image.fromarray(ren.render())
        g, now = ImageDraw.Draw(im), [s for s in says if s[0] <= t]
        g.rectangle((0, H - 64, W, H), fill=(15, 18, 22))
        g.text((24, H - 48), now[-1][1] if now else "", font=big, fill="white")
        g.text((24, 16), f'"{a.request}"', font=small, fill="white", stroke_width=2, stroke_fill="black")
        g.text((W - 90, 16), f"{t:4.1f} s", font=small, fill="white", stroke_width=2, stroke_fill="black")
        ff.stdin.write(np.asarray(im).tobytes())
    ff.stdin.close(); ff.wait()


if __name__ == "__main__":
    main()
