#!/usr/bin/env python3
"""The strict rack after the same number of practice episodes. Left: the model's own advice. Right: one sentence from a teacher.

    MUJOCO_GL=egl python film.py runs/hardrack-own-0.json runs/hardrack-told-0.json EPISODES 9100010 clip.mp4        (also needs pillow and ffmpeg)
"""
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from steer import KINDS, NAMES, Body                # first: it sets the path to the robot

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Q04-show-and-tell"))
from clip import FONT, FPS, H, W, rack              # noqa: E402


def film(params, seed):
    w = KINDS["hardrack"](seed)
    p = np.zeros(len(NAMES))
    p[[i for i, n in enumerate(NAMES) if not n.startswith("move")]] = params
    b = Body(p, w.observe())
    w.m.vis.global_.offwidth, w.m.vis.global_.offheight = W, H
    w.m.vis.quality.shadowsize, w.m.vis.quality.offsamples = 1024, 2
    ren = mujoco.Renderer(w.m, H, W)
    ren.scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = (.18, 0, .62), 2.6, (125, -125)[w.trial["side"]], -8
    frames, k, going = [], 0, True
    while going or len(frames) < 9.3 * FPS:
        if going:
            going = w.step(b.act(w.observe()))
        if k % (100 // FPS) == 0:
            if going or not frames:
                ren.update_scene(w.d, cam)
                rack(ren.scene, w.target, w.run > 0 or w.held)
                frames.append(ren.render().copy())
            else:
                frames.append(frames[-1])           # the trial is over: hold the last picture
        k += 1
    return frames, w.result()


if __name__ == "__main__":
    left, right, episodes, seed, out = sys.argv[1], sys.argv[2], sys.argv[3], int(sys.argv[4]), sys.argv[5]
    runs = [json.loads(Path(p).read_text())["fresh"][episodes] for p in (left, right)]
    with Pool(2) as pool:
        films = pool.starmap(film, [(r["params"], seed) for r in runs])
    print([r for _, r in films])
    big, small = ImageFont.truetype(FONT, 24), ImageFont.truetype(FONT, 18)
    label = Image.new("RGBA", (2 * W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(label)
    for i, (name, run, (_, r)) in enumerate(zip(("The model's own advice", "Teacher: “come in from the side”"), runs, films)):
        d.rectangle((i * W, 0, (i + 1) * W, 84), fill=(16, 20, 26, 255))
        d.text((i * W + 20, 12), name, font=big, fill="white")
        end = "fell" if r["fell"] else "reached, held, stood up" if r["success"] else "pushed the rack away" if r["fact"] else "no full hold"
        d.text((i * W + 20, 50), f"This trial: {end}. After {episodes} tries: {run['success']} of 100.", font=small, fill=(190, 200, 210))
    d.line((W, 0, W, H), fill="white", width=2)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{2 * W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for a, b in zip(*(f for f, _ in films)):
        im = Image.fromarray(np.hstack([a, b]))
        im.paste(label, (0, 0), label)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    sys.exit(ff.wait())
