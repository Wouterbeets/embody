"""Film an outing from its recorded joint positions (OUT/private/film.npy, 25 frames per simulated second).

    MUJOCO_GL=egl python film.py --out OUT --layout 54 [--seed 777] --video outing.mp4 [--speed 4] [--from S --to S] [--stills S,S,S dir]
"""
import argparse
import json
import math
import os
import subprocess
import sys
import textwrap
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parents[1] / "robocasa"), str(HERE)]
ap = argparse.ArgumentParser()
ap.add_argument("--out", required=True); ap.add_argument("--layout", type=int, required=True); ap.add_argument("--seed", type=int, default=777)
ap.add_argument("--video"); ap.add_argument("--speed", type=int, default=4); ap.add_argument("--from", type=float, default=0, dest="t0"); ap.add_argument("--to", type=float, default=1e9)
ap.add_argument("--stills", nargs=2); ap.add_argument("--size", default="960x540")
a = ap.parse_args()
import yaml
yaml.safe_load = lambda f: yaml.load(f, Loader=yaml.CSafeLoader)
import mujoco
import numpy as np
import robosuite
import world
import house
from PIL import Image, ImageDraw, ImageFont

site = json.loads((HERE / "sites.json").read_text())[str(a.layout)]
house.House.hoop = dict(pos=tuple(site["hoop"][:2]), yaw=site["hoop"][2])
env = robosuite.make("House", robots=["SonicG1"], controller_configs=world.G1_PD_CFG, has_renderer=False, has_offscreen_renderer=True, use_camera_obs=False, ignore_done=True, control_freq=500,
                     layout_ids=a.layout, style_ids=a.layout, seed=a.seed, generative_textures=None, obj_registries=("objaverse", "lightwheel"))
env.reset()
m, d = env.sim.model._model, env.sim.data._data
Q, bets, rec = np.load(f"{a.out}/private/film.npy"), json.load(open(f"{a.out}/private/bets.json")) if Path(f"{a.out}/private/bets.json").exists() else [], json.load(open(f"{a.out}/receipt.json"))
W, H = map(int, a.size.split("x"))
m.vis.global_.offwidth, m.vis.global_.offheight = max(W, 640), max(H, 480)
R, o = mujoco.Renderer(m, H, W), mujoco.MjvOption(); o.geomgroup[0] = 0
root = int(m.jnt_qposadr[m.body_jntadr[m.body("robot0_pelvis").id]])
robot = {b for b in range(m.nbody) if m.body(b).name.startswith(("robot0_", "gripper0_", "ball"))}
cam, gid = mujoco.MjvCamera(), np.array([-1], np.int32)
hoop = np.array([*site["hoop"][:2], 1.2])
font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", H // 24) if Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf").exists() else ImageFont.load_default()
small = font.font_variant(size=H // 32) if hasattr(font, "font_variant") else font
SAY = dict(Shoot="Shoot 5 hoops", PickPlaceCounterToSink="Put the food in the sink", TurnOnSinkFaucet="Turn on the tap", TurnOnMicrowave="Start the microwave", StartCoffeeMachine="Start the coffee",
           OpenCabinet="Open the cabinet", OpenDrawer="Open the drawer", CloseDrawer="Close the drawer", OpenMicrowave="Open the microwave")


def clear(p, az, el, want):
    """How far back a camera can stand from p before a wall or cupboard is in between."""
    u = -np.array([math.cos(el) * math.cos(az), math.cos(el) * math.sin(az), math.sin(el)]); q, got = p.copy(), 0.
    for _ in range(8):
        h = mujoco.mj_ray(m, d, q, u, None, 1, -1, gid)
        if h < 0 or got + h > want: return want
        if m.geom_bodyid[gid[0]] not in robot: return got + h - .1
        q, got = q + (h + .03) * u, got + h + .03
    return want


state = dict(az=None, dist=2.6, look=None)


def shoot(k, doing):
    d.qpos[:] = Q[k]; mujoco.mj_forward(m, d)
    p, q = d.qpos[root:root + 3].copy(), d.qpos[root + 3:root + 7]
    yaw = math.atan2(2 * (q[0] * q[3] + q[1] * q[2]), 1 - 2 * (q[2] ** 2 + q[3] ** 2))
    p[2] = max(.5, p[2]) + .25
    if doing == "Shoot" and np.linalg.norm(p[:2] - site["spot"][:2]) < .6: look, want, el, tries = (.5 * p + .5 * hoop), 3.6, math.radians(-12), (90, -90, 60, -60, 120, -120)
    else: look, want, el, tries = p, 2.7, math.radians(-24), (35, -35, 70, -70, 110, -110, 150, -150)
    if state["az"] is None or clear(look, state["az"], el, want) < .75 * want or k % 250 == 0:
        c = [(min(want, clear(look, yaw + math.radians(t), el, want)) - .1 * i, yaw + math.radians(t)) for i, t in enumerate(tries)]
        best = max(c)
        if state["az"] is None or best[0] > clear(look, state["az"], el, want) + .4: state["az"] = best[1]
    state["dist"] += .15 * (max(.9, clear(look, state["az"], el, want)) - state["dist"]) if state["look"] is not None else 0
    state["look"] = look if state["look"] is None or np.linalg.norm(look - state["look"]) > 1.5 else state["look"] + .2 * (look - state["look"])
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = state["look"], state["dist"], math.degrees(state["az"]), math.degrees(el)
    R.update_scene(d, cam, o); return R.render()


def label(img, k):
    t = (k + 1) * 20
    doing = next((b[2] for b in reversed(bets) if b[0] <= t), None)
    made = sum("basket" in e and e["tick"] <= t for e in rec["log"]); held = [e["held"] for e in rec["log"] if "held" in e and e["tick"] <= t]
    im = Image.fromarray(img); dr = ImageDraw.Draw(im, "RGBA"); h = H // 11
    dr.rectangle([0, H - h, W, H], fill=(0, 0, 0, 170))
    dr.text((h // 3, H - h + h // 4), SAY.get(doing, "Getting up" if t < 2000 else ""), font=font, fill="white")
    r = f"baskets {made}   jobs {len(held)}/{rec['jobs']}   {t * .002:.0f} s"
    dr.text((W - h // 3 - dr.textlength(r, font=font), H - h + h // 4), r, font=font, fill="white")
    words = next((w for w in reversed(rec.get("mind") or []) if w["tick"] <= t + 20), None)
    if words:                               # a mind was asked: what it was told, and what it last said
        rows = [("white", f"\u201c{rec['story']}\u201d")] if rec.get("story") else []
        rows += [("#ffd479", x) for x in textwrap.wrap("Robot: " + words["say"], int(W / small.getlength("n") * 1.12))]
        dr.rectangle([0, 0, W, h // 3 + len(rows) * H // 24], fill=(0, 0, 0, 170))
        for i, (c, x) in enumerate(rows): dr.text((h // 3, h // 6 + i * H // 24), x, font=small, fill=c)
    return im, doing


def frame(k):
    t = (k + 1) * 20
    return label(shoot(k, next((b[2] for b in reversed(bets) if b[0] <= t), None)), k)[0]


if a.stills:
    Path(a.stills[1]).mkdir(parents=True, exist_ok=True)
    for s in a.stills[0].split(","):
        state.update(az=None, look=None, dist=2.6)
        for k in range(max(0, int(float(s) * 25) - 5), min(len(Q), int(float(s) * 25) + 1)): im = frame(k)
        im.save(f"{a.stills[1]}/{float(s):06.1f}.jpg", quality=88)
if a.video:
    ff = subprocess.Popen(["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", "25", "-i", "-", "-c:v", "libx264", "-crf", "24", "-pix_fmt", "yuv420p", a.video], stdin=subprocess.PIPE)
    for k in range(int(a.t0 * 25), min(len(Q), int(min(a.to, 1e6) * 25)), a.speed):
        last = np.asarray(frame(k)).tobytes(); ff.stdin.write(last)
    if a.to * 25 >= len(Q):
        last = np.asarray(frame(len(Q) - 1)).tobytes()
        for _ in range(75): ff.stdin.write(last)            # the last picture stands for 3 s
    ff.stdin.close(); ff.wait()
