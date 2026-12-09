#!/usr/bin/env python3
"""Render 3D MuJoCo GIFs & MP4s from the real recorded 25 Hz trajectory.bin files:
  1. 05_blind_18dof_floor_to_sprint_5p6s.gif  (motor-babble -> floor stand-up -> 5.642s 10m sprint PR)
  2. 06_unitree_g1_blind_standup_metis_vs_fresh.gif  (side-by-side 29-DOF Unitree G1 stand-up)
  3. 07_unitree_g1_subsidiary_tree_getup.gif  (29-DOF Unitree G1 3-layer Subsidiary Predictive Tree)
"""
from __future__ import annotations

import os
import shutil
import struct
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

REPO = Path(__file__).resolve().parent.parent
OUT = REPO / "demos"
OUT.mkdir(parents=True, exist_ok=True)

import importlib.util  # noqa: E402

_s18 = importlib.util.spec_from_file_location("fts_model", REPO / "bench" / "floor_to_sprint" / "model.py")
assert _s18 and _s18.loader
fts_model = importlib.util.module_from_spec(_s18)
_s18.loader.exec_module(fts_model)
HUMANOID_ARENA_XML = fts_model.HUMANOID_ARENA_XML

_spec = importlib.util.spec_from_file_location("g1_model", REPO / "bench" / "unitree_g1" / "model.py")
assert _spec and _spec.loader
g1_model = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(g1_model)


def load_fonts():
    def tf(name, sz):
        for base in ("/usr/share/fonts/TTF", "/usr/share/fonts/OTF", "/usr/share/fonts/truetype/dejavu"):
            p = Path(base) / name
            if p.exists():
                try:
                    return ImageFont.truetype(str(p), sz)
                except Exception:
                    pass
        return ImageFont.load_default()
    return {
        "lg": tf("JetBrainsMonoNerdFont-Bold.ttf", 20),
        "md": tf("JetBrainsMonoNerdFont-Bold.ttf", 15),
        "sm": tf("JetBrainsMonoNerdFont-Regular.ttf", 13),
    }


def read_clip(traj_path: Path, t0: float, t1: float, step: int = 1) -> tuple[np.ndarray, int]:
    with open(traj_path, "rb") as f:
        _, nq, hz = struct.unpack("<8sii", f.read(16))
        i0 = max(0, int(t0 * hz))
        n = max(1, int((t1 - t0) * hz))
        f.seek(16 + i0 * nq * 4)
        raw = f.read(n * nq * 4)
    arr = np.frombuffer(raw, dtype=np.float32).reshape(-1, nq)
    return arr[::step], hz


def encode_video_and_gif(frames_dir: Path, stem: str, fps: int = 20) -> None:
    mp4 = OUT / f"{stem}.mp4"
    gif = OUT / f"{stem}.gif"
    pat = str(frames_dir / "f_%05d.png")
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-framerate", str(fps), "-i", pat,
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "20", "-movflags", "+faststart",
            str(mp4),
        ],
        check=True,
    )
    palette = frames_dir / "palette.png"
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-framerate", str(fps), "-i", pat,
            "-vf", "palettegen=max_colors=192:stats_mode=diff",
            str(palette),
        ],
        check=True,
    )
    subprocess.run(
        [
            "ffmpeg", "-y", "-loglevel", "error",
            "-framerate", str(fps), "-i", pat, "-i", str(palette),
            "-lavfi", "paletteuse=dither=bayer:bayer_scale=3",
            str(gif),
        ],
        check=True,
    )
    print(f"Saved {gif.name} ({gif.stat().st_size / 1e6:.2f} MB) and {mp4.name} ({mp4.stat().st_size / 1e6:.2f} MB)", flush=True)


def make_cam(lookat, dist=2.8, elev=-18.0, azim=125.0) -> mujoco.MjvCamera:
    cam = mujoco.MjvCamera()
    cam.type = mujoco.mjtCamera.mjCAMERA_FREE
    cam.lookat[:] = lookat
    cam.distance = dist
    cam.elevation = elev
    cam.azimuth = azim
    return cam


def render_18dof_highlight(fonts) -> None:
    print("Rendering 05_blind_18dof_floor_to_sprint_5p6s...", flush=True)
    m = mujoco.MjModel.from_xml_string(HUMANOID_ARENA_XML)
    d = mujoco.MjData(m)
    W, H = 960, 540
    VX, VY, VW, VH = 0, 56, W, H - 56
    m.vis.global_.offwidth = max(m.vis.global_.offwidth, VW)
    m.vis.global_.offheight = max(m.vis.global_.offheight, VH)
    renderer = mujoco.Renderer(m, height=VH, width=VW)

    traj = REPO / "bench/floor_to_sprint/results/20261206T163120Z-fts720m-supine-blind-neon-12h-agy-gemini-4-neon-medium/trajectory.bin"
    # Chapters: (title, subtitle, t0, t1, stride, dist, azim)
    chapters = [
        ("1. BLIND WAKE-UP (T+0:52) — Motor-Babbling 18 Shuffled Motors", "Zero priors · Lying flat on back · Dual limb+motor streams", 51.5, 54.5, 1, 2.3, 120.0),
        ("2. FIRST FLOOR-TO-STAND (T+50:49) — Zero Human Resets", "Child-pose -> Kneel -> Lunge-stand · 2.5 us C shm reflex", 3038.0, 3050.5, 2, 2.7, 130.0),
        ("3. 10m SPRINT PR: 5.642 s (T+307m) — Peak 2.53 m/s", "Self-coached Run #15 (PR 34.53s -> 5.642s) · 401/402 floor recoveries", 18427.5, 18435.5, 1, 3.6, 112.0),
    ]

    tmp = Path(tempfile.mkdtemp(prefix="gif18-"))
    fidx = 0
    try:
        for title, sub, t0, t1, stride, dist, azim in chapters:
            clip, hz = read_clip(traj, t0, t1, step=stride)
            for k, qpos in enumerate(clip):
                d.qpos[:] = qpos
                mujoco.mj_forward(m, d)
                x, y, z = float(qpos[0]), float(qpos[1]), float(qpos[2])
                cam = make_cam([x, y, max(0.38, z * 0.85)], dist=dist, elev=-17.0, azim=azim)
                renderer.update_scene(d, camera=cam)
                rgb = renderer.render()

                canvas = Image.new("RGB", (W, H), (14, 18, 26))
                canvas.paste(Image.fromarray(rgb), (VX, VY))
                draw = ImageDraw.Draw(canvas)
                draw.rectangle([0, 0, W, VY], fill=(16, 22, 32))
                draw.text((16, 7), title, fill=(90, 235, 175), font=fonts["md"])
                draw.text((16, 30), sub, fill=(195, 208, 224), font=fonts["sm"])
                t_now = t0 + k * stride / hz
                spd = 0.0
                if k > 0:
                    dt = stride / hz
                    spd = float(np.hypot(clip[k, 0] - clip[k - 1, 0], clip[k, 1] - clip[k - 1, 1]) / dt)
                hud = f"t={t_now:7.1f}s  x={x:5.2f}m  z={z:4.2f}m  v={spd:4.2f}m/s"
                draw.rectangle([W - 355, H - 32, W - 8, H - 6], fill=(14, 18, 26))
                draw.text((W - 347, H - 27), hud, fill=(248, 206, 86), font=fonts["sm"])
                canvas.save(tmp / f"f_{fidx:05d}.png")
                fidx += 1
        encode_video_and_gif(tmp, "05_blind_18dof_floor_to_sprint_5p6s", fps=20)
    finally:
        renderer.close()
        shutil.rmtree(tmp, ignore_errors=True)


def render_g1_side_by_side(fonts) -> None:
    print("Rendering 06_unitree_g1_blind_standup_metis_vs_fresh...", flush=True)
    xml_path = g1_model.build_arena_xml()
    m1 = mujoco.MjModel.from_xml_path(str(xml_path))
    d1 = mujoco.MjData(m1)
    m2 = mujoco.MjModel.from_xml_path(str(xml_path))
    d2 = mujoco.MjData(m2)

    PW, PH = 480, 440
    W, H = PW * 2 + 8, PH + 64
    for m in (m1, m2):
        m.vis.global_.offwidth = max(m.vis.global_.offwidth, PW)
        m.vis.global_.offheight = max(m.vis.global_.offheight, PH)
    r1 = mujoco.Renderer(m1, height=PH, width=PW)
    r2 = mujoco.Renderer(m2, height=PH, width=PW)

    p_metis = REPO / "bench/unitree_g1/results/20261206T194943Z-g1-720m-metis-ab-12h-agy-gemini-4-neon-medium/trajectory.bin"
    p_fresh = REPO / "bench/unitree_g1/results/20261206T194941Z-g1-720m-fresh-ab-12h-agy-gemini-4-neon-medium/trajectory.bin"
    c_metis, hz = read_clip(p_metis, 7297.5, 7311.5, step=2)
    c_fresh, _ = read_clip(p_fresh, 7298.5, 7312.5, step=2)
    n = min(len(c_metis), len(c_fresh))

    tmp = Path(tempfile.mkdtemp(prefix="gifg1ab-"))
    try:
        for k in range(n):
            qm, qf = c_metis[k], c_fresh[k]
            d1.qpos[:] = qm
            mujoco.mj_forward(m1, d1)
            d2.qpos[:] = qf
            mujoco.mj_forward(m2, d2)

            cam1 = make_cam([float(qm[0]), float(qm[1]), max(0.35, float(qm[2]) * 0.85)], dist=2.3, elev=-16.0, azim=130.0)
            cam2 = make_cam([float(qf[0]), float(qf[1]), max(0.35, float(qf[2]) * 0.85)], dist=2.3, elev=-16.0, azim=130.0)
            r1.update_scene(d1, camera=cam1)
            r2.update_scene(d2, camera=cam2)

            canvas = Image.new("RGB", (W, H), (14, 18, 26))
            canvas.paste(Image.fromarray(r1.render()), (0, 64))
            canvas.paste(Image.fromarray(r2.render()), (PW + 8, 64))
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([0, 0, W, 64], fill=(16, 22, 32))
            draw.text((14, 6), "UNITREE G1 (29-DOF, 6ms lag, back-EMF, blind shuffled) — Floor-to-Stand A/B", fill=(235, 242, 250), font=fonts["md"])
            draw.text((14, 34), f"WITH METIS · z={qm[2]:.2f}m · 100.1s stand · 5 falls · 20.7% wear", fill=(85, 238, 168), font=fonts["sm"])
            draw.text((PW + 20, 34), f"FRESH (NO METIS) · z={qf[2]:.2f}m · 3.2s stand · 44 falls · 152.9% wear", fill=(255, 165, 92), font=fonts["sm"])
            canvas.save(tmp / f"f_{k:05d}.png")
        encode_video_and_gif(tmp, "06_unitree_g1_blind_standup_metis_vs_fresh", fps=16)
    finally:
        r1.close()
        r2.close()
        shutil.rmtree(tmp, ignore_errors=True)


def render_g1_tree(fonts) -> None:
    print("Rendering 07_unitree_g1_subsidiary_tree_getup...", flush=True)
    xml_path = g1_model.build_arena_xml()
    m = mujoco.MjModel.from_xml_path(str(xml_path))
    d = mujoco.MjData(m)
    W, H = 880, 500
    VX, VY, VW, VH = 0, 58, W, H - 58
    m.vis.global_.offwidth = max(m.vis.global_.offwidth, VW)
    m.vis.global_.offheight = max(m.vis.global_.offheight, VH)
    renderer = mujoco.Renderer(m, height=VH, width=VW)

    p_tree = REPO / "bench/unitree_g1/results/20261206T204907Z-g1-720m-tree-ab-12h-agy-gemini-4-neon-medium/trajectory.bin"
    clip, hz = read_clip(p_tree, 3963.5, 3973.5, step=2)
    tmp = Path(tempfile.mkdtemp(prefix="gifg1tree-"))
    try:
        for k, qpos in enumerate(clip):
            d.qpos[:] = qpos
            mujoco.mj_forward(m, d)
            x, y, z = float(qpos[0]), float(qpos[1]), float(qpos[2])
            cam = make_cam([x, y, max(0.35, z * 0.85)], dist=2.3, elev=-16.0, azim=132.0)
            renderer.update_scene(d, camera=cam)
            canvas = Image.new("RGB", (W, H), (14, 18, 26))
            canvas.paste(Image.fromarray(renderer.render()), (VX, VY))
            draw = ImageDraw.Draw(canvas)
            draw.rectangle([0, 0, W, VY], fill=(16, 22, 32))
            draw.text((16, 7), "UNITREE G1 (29-DOF) — 3-Layer Subsidiary Predictive Tree (embody-tree)", fill=(120, 210, 255), font=fonts["md"])
            draw.text((16, 31), "L2 tactic (10Hz) -> L1 gait (250Hz shm) -> L0 shared motor_pd (500Hz, 5us) · 36k+ kept bets · 0% wear", fill=(195, 208, 224), font=fonts["sm"])
            hud = f"t={3963.5 + k*2/hz:6.1f}s  pelvis_z={z:4.2f}m  wear=0.0%  auto-fallbacks=42"
            draw.rectangle([W - 430, H - 32, W - 8, H - 6], fill=(14, 18, 26))
            draw.text((W - 422, H - 27), hud, fill=(90, 235, 175), font=fonts["sm"])
            canvas.save(tmp / f"f_{k:05d}.png")
        encode_video_and_gif(tmp, "07_unitree_g1_subsidiary_tree_getup", fps=16)
    finally:
        renderer.close()
        shutil.rmtree(tmp, ignore_errors=True)


def main() -> int:
    fonts = load_fonts()
    render_18dof_highlight(fonts)
    render_g1_side_by_side(fonts)
    render_g1_tree(fonts)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
