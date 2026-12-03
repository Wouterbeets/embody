#!/usr/bin/env python3
"""Render a high-quality studio GIF + MP4 from a saved pendulum ladder solve trace."""
from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

BENCH = Path(__file__).resolve().parent
sys.path.insert(0, str(BENCH))
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from world import PendulumWorld, project_to_image  # noqa: E402

TRAIL_RGB = {
    2: (120, 230, 255),
    3: (255, 110, 120),
    4: (195, 130, 255),
    5: (70, 250, 180),
    6: (252, 235, 95),
    7: (252, 110, 225),
    8: (95, 245, 255),
    9: (255, 148, 82),
    10: (240, 248, 255),
}


def load_fonts():
    try:
        fb = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf", 18)
        fs = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Regular.ttf", 14)
        fl = ImageFont.truetype("/usr/share/fonts/TTF/JetBrainsMonoNerdFont-Bold.ttf", 22)
        return fb, fs, fl
    except Exception:
        d = ImageFont.load_default()
        return d, d, d


def annotate(rgb: np.ndarray, trail_px: list[tuple[int, int]], obs: dict, w_obj: PendulumWorld,
             solve_idx: int, need_solves: int, wall_min: float, label: str, fonts) -> Image.Image:
    fb, fs, fl = fonts
    img = Image.fromarray(rgb).convert("RGBA")
    overlay = Image.new("RGBA", img.size, (0, 0, 0, 0))
    draw = ImageDraw.Draw(overlay)

    n = len(trail_px)
    r, g, b = TRAIL_RGB.get(w_obj.links, (140, 255, 210))
    for i in range(1, n):
        alpha = int(24 + 225 * (i / n) ** 1.5)
        width = 2 if i < n * 0.65 else 4
        draw.line([trail_px[i - 1], trail_px[i]], fill=(r, g, b, alpha), width=width)

    img = Image.alpha_composite(img, overlay).convert("RGB")
    d = ImageDraw.Draw(img)
    W, H = img.size

    # Top bar HUD
    d.rectangle([14, 12, W - 14, 72], fill=(12, 16, 26))
    d.rectangle([14, 12, W - 14, 72], outline=(56, 74, 108), width=2)

    title = f"{label}  |  {w_obj.links}-Link Inverted Pendulum (500 Hz Black-Box)"
    t_s = obs["t"] * w_obj.dt_ctrl
    streak_s = w_obj.cur_streak * w_obj.dt_ctrl
    need_s = w_obj.need_streak * w_obj.dt_ctrl
    stats = f"t = {t_s:4.2f}s   hold = {streak_s:4.2f}/{need_s:.2f}s   tip_z = {obs['tip_z']:+5.2f}m   solve #{solve_idx}/{need_solves}   T+{wall_min:.1f}m"
    d.text((28, 20), title, fill=(236, 242, 252), font=fb)
    d.text((28, 45), stats, fill=(164, 182, 210), font=fs)

    if w_obj.cur_streak >= w_obj.need_streak:
        st_txt, st_col = "SOLVED!", (72, 245, 162)
    elif obs["upright"]:
        st_txt, st_col = "BALANCED", (72, 245, 162)
    else:
        st_txt, st_col = "SWINGING", (250, 192, 76)
    d.text((W - 160, 26), st_txt, fill=st_col, font=fl)

    # Bottom hold-progress bar
    bar_x0, bar_x1, bar_y0, bar_y1 = 14, W - 14, H - 24, H - 12
    d.rectangle([bar_x0, bar_y0, bar_x1, bar_y1], fill=(18, 24, 36), outline=(56, 74, 108), width=1)
    frac = min(1.0, w_obj.cur_streak / max(1, w_obj.need_streak))
    if frac > 0:
        fill_x = int(bar_x0 + 2 + (bar_x1 - bar_x0 - 4) * frac)
        d.rectangle([bar_x0 + 2, bar_y0 + 2, fill_x, bar_y1 - 2], fill=(72, 245, 162))
    return img


def render_trace(trace_path: Path, gif_out: Path, mp4_out: Path | None, width: int = 960, height: int = 600, fps: int = 30, label: str = "embody + self") -> None:
    meta = json.loads(trace_path.read_text())
    links = int(meta["links"])
    ep_seed = int(meta["ep_seed"])
    u_trace = meta["u_trace"]
    solve_idx = int(meta.get("level_solves", 1))
    need_solves = int(meta.get("need_solves", 3))
    wall_min = float(meta.get("wall_s", 0.0)) / 60.0

    w = PendulumWorld(links=links, seed=ep_seed, steps=max(len(u_trace) + 50, 5000), regime="nominal", plant="ladder")
    renderer = mujoco.Renderer(w.model, height=height, width=width)
    fonts = load_fonts()

    frame_every = max(1, int(round((1.0 / fps) / w.dt_ctrl)))
    trail_len = max(12, int(round(0.32 / w.dt_ctrl)))
    trail_px: list[tuple[int, int]] = []
    frames: list[Image.Image] = []

    try:
        o = w.obs()
        for i, u in enumerate(u_trace):
            pt = project_to_image(w.model, w.data, "side", width, height, w.data.site_xpos[w.tip_id])
            if pt is not None:
                trail_px.append(pt)
                if len(trail_px) > trail_len:
                    trail_px = trail_px[-trail_len:]
            if i % frame_every == 0 or i == len(u_trace) - 1:
                renderer.update_scene(w.data, camera="side")
                rgb = renderer.render()
                frames.append(annotate(rgb, trail_px, o, w, solve_idx, need_solves, wall_min, label, fonts))
            o = w.step(float(u))
        # Hold final solved frame for 0.8s so viewer sees the celebration clearly
        if frames:
            for _ in range(int(fps * 0.8)):
                frames.append(frames[-1])
    finally:
        renderer.close()

    if not frames:
        return

    gif_out.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(prefix="pend-render-") as td:
        for idx, fr in enumerate(frames):
            fr.save(os.path.join(td, f"f_{idx:05d}.png"))
        inp = os.path.join(td, "f_%05d.png")
        pal = os.path.join(td, "palette.png")
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", inp,
             "-vf", "palettegen=max_colors=256:stats_mode=diff", pal],
            check=True,
        )
        subprocess.run(
            ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", inp, "-i", pal,
             "-lavfi", "paletteuse=dither=sierra2_4a:diff_mode=rectangle", str(gif_out)],
            check=True,
        )
        if mp4_out is not None:
            mp4_out.parent.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(fps), "-i", inp,
                 "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
                 "-movflags", "+faststart", str(mp4_out)],
                check=True,
            )


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--trace", required=True)
    ap.add_argument("--gif", required=True)
    ap.add_argument("--mp4", default="")
    ap.add_argument("--width", type=int, default=960)
    ap.add_argument("--height", type=int, default=600)
    ap.add_argument("--fps", type=int, default=30)
    ap.add_argument("--label", default="embody + self")
    a = ap.parse_args()
    render_trace(
        Path(a.trace),
        Path(a.gif),
        Path(a.mp4) if a.mp4 else None,
        width=a.width, height=a.height, fps=a.fps, label=a.label,
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
