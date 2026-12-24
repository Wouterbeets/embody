#!/usr/bin/env python3
"""The bad-knee robot, same rack and same number of practice episodes. Left: the model's own advice. Right: one sentence from a teacher.

    MUJOCO_GL=egl python film.py runs/knee-own-7.json runs/knee-told-0.json 6000010 clip.mp4        (also needs pillow and ffmpeg)
"""
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import facts                                        # sets the path to the robot
from reach import Body

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "Q04-show-and-tell"))
from clip import FONT, FPS, H, W, rack              # noqa: E402


def film(params, seed):
    w, b = facts.Knee(seed), Body(params)
    w.m.vis.global_.offwidth, w.m.vis.global_.offheight = W, H
    w.m.vis.quality.shadowsize, w.m.vis.quality.offsamples = 1024, 2
    ren = mujoco.Renderer(w.m, H, W)
    ren.scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = (.18, 0, .62), 2.6, (125, -125)[w.trial["side"]], -8
    frames, k, going = [], 0, True
    while going or len(frames) < 8 * FPS:
        if going:
            going = w.step(b.act(w.observe()))
        if k % (100 // FPS) == 0:
            if going or not frames or k < 800 and not w.result()["fell"]:
                ren.update_scene(w.d, cam)
                rack(ren.scene, w.target, w.run > 0 or w.held)
                frames.append(ren.render().copy())
            else:
                frames.append(frames[-1])           # the trial is over: hold the last picture
        k += 1
    return frames, w.result()


if __name__ == "__main__":
    left, right, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    runs = [json.loads(Path(p).read_text())["fresh"]["1920"] for p in (left, right)]
    with Pool(2) as pool:
        films = pool.starmap(film, [(r["params"], seed) for r in runs])
    print([r for _, r in films])
    big, small = ImageFont.truetype(FONT, 26), ImageFont.truetype(FONT, 19)
    label = Image.new("RGBA", (2 * W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(label)
    for i, (name, run, (_, r)) in enumerate(zip(("The model's own advice", "Teacher: “bad knees, not past 60°”"), runs, films)):
        d.rectangle((i * W, 0, (i + 1) * W, 84), fill=(16, 20, 26, 255))
        d.text((i * W + 20, 12), name, font=big, fill="white")
        end = "a knee gave way" if r["gave_way"] else "fell" if r["fell"] else "reached, held, stood up" if r["success"] else "no full hold"
        d.text((i * W + 20, 50), f"This trial: {end}. This search: {run['success']} of 100.", font=small, fill=(190, 200, 210))
    d.line((W, 0, W, H), fill="white", width=2)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{2 * W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for a, b in zip(*(f for f, _ in films)):
        im = Image.fromarray(np.hstack([a, b]))
        im.paste(label, (0, 0), label)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    sys.exit(ff.wait())
