#!/usr/bin/env python3
"""Films. Needs pillow and ffmpeg.

    MUJOCO_GL=egl python film.py chain OUT.mp4 SEED "Title|note" PARAMS.json ["Title|note" PARAMS.json]     the whole job, one robot or two side by side
    MUJOCO_GL=egl python film.py stage OUT.mp4 SEED "Title|note" STAGE PARAMS.json                          one stage from its opening
PARAMS.json holds {stage: {knob: value}} for a chain and {knob: value} for a stage.
"""
import json
import subprocess
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

import practice
import stages

W, H, FPS = 720, 720, 25
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


class Camera:
    def __init__(self):
        self.frames, self.r = [], None

    def __call__(self, w, stage):
        if self.r is None:
            m = w.m
            m.vis.global_.offwidth, m.vis.global_.offheight = W, H
            m.vis.quality.shadowsize, m.vis.quality.offsamples = 1024, 2
            self.r = mujoco.Renderer(m, H, W)
            self.r.scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0
            self.r.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = 0
            c = self.c = mujoco.MjvCamera()
            c.lookat[:], c.distance, c.azimuth, c.elevation = (w.x0 + .32, 0, .66), 1.75, (128, -128)[w.side], -14
        if (w.t // 5) % (100 // FPS) == 0:
            self.r.update_scene(w.d, self.c)
            self.frames.append(self.r.render().copy())


def write(out, shots):
    big, small = ImageFont.truetype(FONT, 26), ImageFont.truetype(FONT, 19)
    n = max(len(f) for f, _ in shots) + FPS
    bar = Image.new("RGB", (W * len(shots), 80), (16, 20, 26))
    d = ImageDraw.Draw(bar)
    for i, (_, text) in enumerate(shots):
        title, _, line = text.partition("|")
        d.text((W * i + 20, 10), title, font=big, fill="white")
        d.text((W * i + 20, 47), line, font=small, fill=(190, 200, 210))
    bar = np.asarray(bar)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W * len(shots)}x{H + 80}", "-r", str(FPS), "-i", "-",
                           "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "21", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    for k in range(n):
        ff.stdin.write(np.vstack([bar, np.hstack([f[min(k, len(f) - 1)] for f, _ in shots])]).tobytes())
    ff.stdin.close()
    return ff.wait()


if __name__ == "__main__":
    kind, out, seed, rest = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4:]
    shots = []
    if kind == "chain":
        for text, file in zip(rest[::2], rest[1::2]):
            cam = Camera()
            print({k: v["success"] for k, v in stages.chain(seed, json.loads(Path(file).read_text()), cam).items()})
            shots.append((cam.frames, text))
    else:
        text, stage, file = rest
        cam = Camera()
        w, begin = practice.opening(stage, seed)
        print(stages.play(w, stage, json.loads(Path(file).read_text()), begin, cam)[0])
        shots.append((cam.frames, text))
    sys.exit(write(out, shots))
