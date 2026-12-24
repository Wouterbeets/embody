#!/usr/bin/env python3
"""Left: where the untaught search ended. Right: the taught one. Same rack, same load, same number of practice episodes.

    MUJOCO_GL=egl python clip.py runs/alone-0.json runs/told-0.json SEED out.mp4        (also needs pillow and ffmpeg)
"""
import json
import subprocess
import sys
from multiprocessing import Pool
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "kit" / "lowrack"))
import mujoco                                       # noqa: E402
import numpy as np                                  # noqa: E402
from PIL import Image, ImageDraw, ImageFont         # noqa: E402

from lowrack import LowRack                         # noqa: E402
from reach import Body                              # noqa: E402

W, H, FPS = 640, 720, 25
FONT = "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"


def rack(scene, target, near):
    """The rack is drawn only: a wire basket under the point, and the point itself."""
    def add(kind, size, pos, rgba):
        g = scene.geoms[scene.ngeom]
        mujoco.mjv_initGeom(g, kind, np.array(size, float), np.array(pos, float), np.eye(3).ravel(), np.array(rgba, np.float32))
        scene.ngeom += 1
    x, y, z = target
    top, grey = z - .07, (.55, .6, .66, 1)
    box = mujoco.mjtGeom.mjGEOM_BOX
    for dx in (-.10, .10):
        for h in (.05, top):
            add(box, (.006, .26, .006), (x + dx + .06, y, h), grey)
        for dy in (-.26, 0, .26):
            add(box, (.006, .006, top / 2), (x + dx + .06, y + dy, top / 2), grey)
    for dy in np.linspace(-.26, .26, 9):
        add(box, (.10, .004, .004), (x + .06, y + dy, top), grey)
    add(mujoco.mjtGeom.mjGEOM_SPHERE, (.04, 0, 0), target, (.2, .8, .35, .9) if near else (1., .55, .1, .8))


def film(params, seed):
    w, b = LowRack(seed), Body(params)
    w.m.vis.global_.offwidth, w.m.vis.global_.offheight = W, H
    w.m.vis.quality.shadowsize, w.m.vis.quality.offsamples = 1024, 2       # there may be no GPU
    ren = mujoco.Renderer(w.m, H, W)
    ren.scene.flags[mujoco.mjtRndFlag.mjRND_REFLECTION] = 0
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = (.18, 0, .62), 2.6, (125, -125)[w.trial["side"]], -8
    frames, k, going = [], 0, True
    while going or len(frames) < 8 * FPS:
        if going:
            going = w.step(b.act(w.observe()))
        if k % (100 // FPS) == 0:
            ren.update_scene(w.d, cam)
            rack(ren.scene, w.target, w.run > 0 or w.held)
            frames.append(ren.render().copy())
        k += 1
    return frames, w.result()


if __name__ == "__main__":
    left, right, seed, out = sys.argv[1], sys.argv[2], int(sys.argv[3]), sys.argv[4]
    jobs = [(json.loads(Path(p).read_text())["fresh"]["1920"]["params"], seed) for p in (left, right)]
    with Pool(2) as pool:
        films = pool.starmap(film, jobs)
    print([r for _, r in films])
    big, small = ImageFont.truetype(FONT, 30), ImageFont.truetype(FONT, 20)
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{2 * W}x{H}", "-r", str(FPS),
                           "-i", "-", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart", out], stdin=subprocess.PIPE)
    label = Image.new("RGBA", (2 * W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(label)
    for i, (name, (_, r)) in enumerate(zip(("Practised alone", "Taught, then practised"), films)):
        d.rectangle((i * W, 0, (i + 1) * W, 84), fill=(16, 20, 26, 255))
        d.text((i * W + 20, 10), name, font=big, fill="white")
        end = "reached, held, stood up" if r["success"] else "fell" if r["fell"] else f"closest {100 * r['gap']:.0f} cm, no full hold" if not r["held"] else "held, did not stand up"
        d.text((i * W + 20, 50), f"1,920 practice episodes: {end}", font=small, fill=(190, 200, 210))
    d.line((W, 0, W, H), fill="white", width=2)
    for a, b in zip(*(f for f, _ in films)):
        im = Image.fromarray(np.hstack([a, b]))
        im.paste(label, (0, 0), label)
        ff.stdin.write(im.tobytes())
    ff.stdin.close()
    sys.exit(ff.wait())
