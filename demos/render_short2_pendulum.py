#!/usr/bin/env python3
"""Render Demo Short #2: 20s 960x600 Black-Box 500 Hz Pendulum Ladder Montage
replaying the actual compiled C reflexes learned from ZERO offline sim script
(2-link -> 3-link -> 4-link -> 5-link from embody v2's 5-rung self, plus any
higher rungs already solved by the 12h continuation!)."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench" / "pendulum"))
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from world import PendulumWorld, project_to_image  # noqa: E402

EMBODY_DIR = REPO / "bench/pendulum/results/20261203T062720Z-ladder60m-v2ab-embody-claude-claude-opus-5-5"
SELF_HOME = EMBODY_DIR / "work/agent/home"
OUT_DIR = REPO / "demos"
OUT_DIR.mkdir(parents=True, exist_ok=True)

TRAIL_RGB = {
    2: (120, 230, 255),
    3: (255, 110, 120),
    4: (195, 130, 255),
    5: (70, 250, 180),
    6: (252, 235, 95),
    7: (252, 110, 225),
}


def load_fonts():
    def tf(name, sz):
        try:
            return ImageFont.truetype(f"/usr/share/fonts/TTF/{name}", sz)
        except Exception:
            return ImageFont.load_default()
    return {
        "xl": tf("JetBrainsMonoNerdFont-Bold.ttf", 30),
        "lg": tf("JetBrainsMonoNerdFont-Bold.ttf", 20),
        "md": tf("JetBrainsMonoNerdFont-Bold.ttf", 15),
        "sm": tf("JetBrainsMonoNerdFont-Regular.ttf", 13),
    }


def find_solving_episode(links: int, cmd_name: str):
    """Run the real compiled C reflex from SELF_HOME against live PendulumWorld until a clean solve."""
    run_path = SELF_HOME / "cap/command" / cmd_name / "run"
    env = dict(os.environ, SELF_HOME=str(SELF_HOME))
    for seed_try in range(1, 30):
        ep_seed = 10000 + links * 1000 + seed_try
        w = PendulumWorld(links=links, seed=ep_seed, steps=5000, regime="nominal", plant="ladder")
        p = subprocess.Popen(
            [str(run_path)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
            text=True, bufsize=1, env=env,
        )
        u_trace = []
        solved = False
        try:
            for tick in range(5000):
                o = w.obs()
                msg = dict(o)
                msg.update({
                    "level": links, "ep": seed_try, "ep_t": tick,
                    "cur_streak": w.cur_streak, "need_streak": w.need_streak,
                    "level_solves": 0, "need_solves": 3, "status": "ok",
                })
                assert p.stdin and p.stdout
                p.stdin.write(json.dumps(msg, separators=(",", ":")) + "\n")
                p.stdin.flush()
                line = p.stdout.readline()
                u = 0.0
                if line:
                    try:
                        d = json.loads(line)
                        if isinstance(d.get("u"), (int, float)):
                            u = float(d["u"])
                    except Exception:
                        pass
                u_trace.append(u)
                o = w.step(u)
                if w.cur_streak >= w.need_streak:
                    solved = True
                    break
                if o["oob"] or o["done"]:
                    break
        finally:
            try:
                p.kill()
                p.wait(timeout=2)
            except Exception:
                pass
        if solved:
            print(f"  L{links} ({cmd_name}) SOLVED on seed={ep_seed} in {len(u_trace)/500.0:.2f}s!", flush=True)
            return ep_seed, u_trace
    raise RuntimeError(f"Could not find solving seed for L{links} {cmd_name}")


def render_clip(links: int, ep_seed: int, u_trace: list[float], solve_min: float,
                frames_dir: str, f_idx: int, fonts, width=960, height=600, fps=30, max_clip_s=4.5) -> int:
    w = PendulumWorld(links=links, seed=ep_seed, steps=len(u_trace) + 50, regime="nominal", plant="ladder")
    renderer = mujoco.Renderer(w.model, height=height, width=width)
    # Speed up slightly if episode > max_clip_s so all 4 rungs fit cleanly in ~20s!
    ep_dur = len(u_trace) / 500.0
    speed = max(1.0, ep_dur / (max_clip_s - 0.5))
    frame_every = max(1, int(round((speed / fps) / w.dt_ctrl)))
    trail_len = max(14, int(round(0.32 / w.dt_ctrl)))
    trail_px: list[tuple[int, int]] = []
    r, g, b = TRAIL_RGB.get(links, (140, 255, 210))

    last_img = None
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
                img = Image.fromarray(rgb).convert("RGBA")
                ov = Image.new("RGBA", img.size, (0, 0, 0, 0))
                od = ImageDraw.Draw(ov)
                n = len(trail_px)
                for k in range(1, n):
                    alpha = int(28 + 220 * (k / n) ** 1.5)
                    od.line([trail_px[k - 1], trail_px[k]], fill=(r, g, b, alpha), width=2 if k < n * 0.65 else 4)
                img = Image.alpha_composite(img, ov).convert("RGB")
                d = ImageDraw.Draw(img)

                # Top HUD
                d.rectangle([14, 12, width - 14, 76], fill=(12, 16, 26), outline=(56, 74, 108), width=2)
                d.text((28, 20), f"embody + self  |  BLACK-BOX {links}-LINK SWING-UP (NO OFFLINE SIM)", fill=(238, 244, 255), font=fonts["md"])
                t_s = o["t"] * w.dt_ctrl
                streak_s = w.cur_streak * w.dt_ctrl
                sp_txt = f" ({speed:.1f}x)" if speed > 1.05 else ""
                d.text((28, 46), f"Rung {links}/5  ·  t = {t_s:4.2f}s{sp_txt}  ·  hold = {streak_s:4.2f}/1.50s  ·  53.8 us C reflex  ·  solved @ T+{solve_min:.1f}m", fill=(164, 182, 210), font=fonts["sm"])

                if w.cur_streak >= w.need_streak:
                    d.text((width - 155, 26), "SOLVED!", fill=(72, 245, 162), font=fonts["lg"])
                elif o["upright"]:
                    d.text((width - 165, 26), "BALANCED", fill=(72, 245, 162), font=fonts["lg"])
                else:
                    d.text((width - 165, 26), "SWINGING", fill=(250, 192, 76), font=fonts["lg"])

                # Bottom hold bar
                d.rectangle([14, height - 24, width - 14, height - 12], fill=(18, 24, 36), outline=(56, 74, 108), width=1)
                frac = min(1.0, w.cur_streak / max(1, w.need_streak))
                if frac > 0:
                    fx = int(16 + (width - 32) * frac)
                    d.rectangle([16, height - 22, fx, height - 14], fill=(72, 245, 162))

                img.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
                last_img = img
                f_idx += 1
            o = w.step(u)
        if last_img is not None:
            for _ in range(int(fps * 0.55)):
                last_img.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
                f_idx += 1
    finally:
        renderer.close()
    return f_idx


def main() -> int:
    FPS = 30
    W, H = 960, 600
    fonts = load_fonts()
    frames_dir = tempfile.mkdtemp(prefix="short2-pend-")
    f_idx = 0

    rungs = [
        (2, "balance", 6.1),
        (3, "balance3", 14.6),
        (4, "balance4", 28.2),
        (5, "balance5", 46.3),
    ]
    for links, cname, smin in rungs:
        ep_seed, u_trace = find_solving_episode(links, cname)
        f_idx = render_clip(links, ep_seed, u_trace, smin, frames_dir, f_idx, fonts, width=W, height=H, fps=FPS, max_clip_s=4.4)

    # 2.4s closing card
    card = Image.new("RGB", (W, H), (10, 14, 22))
    d = ImageDraw.Draw(card)
    d.rectangle([36, 120, W - 36, H - 120], fill=(15, 21, 34), outline=(72, 245, 162), width=3)
    d.text((84, 165), "BLACK-BOX 500 Hz PENDULUM LADDER", fill=(238, 244, 255), font=fonts["xl"])
    d.text((84, 225), "Zero offline simulator script. Pure live 500 Hz telemetry.", fill=(164, 184, 214), font=fonts["lg"])
    d.text((84, 285), "•  embody + self: 2 -> 5 links solved (53.8 us C, $12.16, 1 L5 OOB)", fill=(72, 245, 162), font=fonts["md"])
    d.text((84, 325), "•  Modular reflexes persisted in self (balance .. balance5)", fill=(120, 225, 255), font=fonts["md"])
    d.text((84, 365), "•  12-hour continuation resumed from 5-rung metis climbing L6+ now", fill=(252, 235, 95), font=fonts["md"])
    d.text((84, 425), "github.com/Wouterbeets/embody", fill=(180, 195, 220), font=fonts["sm"])
    for _ in range(int(FPS * 2.4)):
        card.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
        f_idx += 1

    print(f"Rendered {f_idx} frames ({f_idx/FPS:.1f}s)")
    mp4_out = OUT_DIR / "02_pendulum_ladder_climb_20s.mp4"
    gif_out = OUT_DIR / "02_pendulum_ladder_climb_20s.gif"
    inp = os.path.join(frames_dir, "f_%05d.png")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", inp,
         "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "18", "-preset", "medium",
         "-movflags", "+faststart", str(mp4_out)],
        check=True,
    )
    pal = os.path.join(frames_dir, "pal.png")
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", inp,
         "-vf", "fps=18,scale=800:-1:flags=lanczos,palettegen=max_colors=256:stats_mode=diff", pal],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", inp, "-i", pal,
         "-lavfi", "fps=18,scale=800:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=sierra2_4a", str(gif_out)],
        check=True,
    )
    print(f"SAVED: {mp4_out} ({mp4_out.stat().st_size//1024} KB), {gif_out} ({gif_out.stat().st_size//1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
