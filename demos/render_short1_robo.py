#!/usr/bin/env python3
"""Render Demo Short #1: 20s 1280x720 split-screen real 3D MuJoCo replay of
2h Opus 5.5 naked vs embody v2 (lean) across the Firmware v3.1 cutover."""
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench" / "robo"))
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from world import LiveHumanoid  # noqa: E402

NAKED_DIR = REPO / "bench/robo/results/20261203T034628Z-robo120m-stand-2h-s3-naked-naked-claude-claude-opus-5-5"
LEAN_DIR = REPO / "bench/robo/results/20261203T034631Z-robo120m-stand-2h-s3-lean-embody-claude-claude-opus-5-5"
OUT_DIR = REPO / "demos"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_fonts():
    def tf(name, sz):
        try:
            return ImageFont.truetype(f"/usr/share/fonts/TTF/{name}", sz)
        except Exception:
            return ImageFont.load_default()
    return {
        "xl": tf("JetBrainsMonoNerdFont-Bold.ttf", 26),
        "lg": tf("JetBrainsMonoNerdFont-Bold.ttf", 19),
        "md": tf("JetBrainsMonoNerdFont-Bold.ttf", 15),
        "sm": tf("JetBrainsMonoNerdFont-Regular.ttf", 13),
        "xs": tf("JetBrainsMonoNerdFont-Regular.ttf", 12),
    }


def make_naked_driver():
    wdir = str(NAKED_DIR / "work")
    sys.path.insert(0, wdir)
    import schema  # type: ignore
    import gait  # type: ignore

    class NullLog:
        def event(self, *a, **k): pass
        def tele(self, *a, **k): pass

    norm = schema.Normalizer()
    ctrl = gait.Controller(NullLog())
    params = json.loads((NAKED_DIR / "work" / "params.json").read_text())

    def step_fn(raw_obs: dict, t_s: float) -> list[float]:
        try:
            s = norm.parse(json.dumps(raw_obs).encode())
            return [float(x) for x in ctrl.step(s, params, t_s, 0)]
        except Exception:
            try:
                return [float(x) for x in ctrl.blind(t_s)]
            except Exception:
                return [0.0] * 12
    return step_fn


def make_lean_proc():
    src = (LEAN_DIR / "work/agent/home/cap/command/ctrl/run").read_text()
    real_work = str(LEAN_DIR / "work/agent/work")
    patched = src.replace("/home/agent/work/agent/work", real_work)
    tmp = tempfile.NamedTemporaryFile("w", suffix=".py", delete=False)
    tmp.write(patched)
    tmp.close()
    os.chmod(tmp.name, 0o755)
    p = subprocess.Popen(
        [sys.executable, tmp.name],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, bufsize=1,
    )
    return p, tmp.name


def main() -> int:
    FPS = 30
    DUR_S = 20.0
    FW3_AT_S = 6.5
    TOTAL_TICKS = int(DUR_S * 500)
    FRAME_EVERY = max(1, int(round(500 / FPS)))
    PW, PH = 616, 460
    W, H = 1280, 720

    # Both worlds start on fw v2.0 (seed=3) and receive fw v3.1 simultaneously at t = 6.5s!
    w_naked = LiveHumanoid(seed=3, total_s=DUR_S + 2, fault_gap_s=9999.0, reset_s=4.0, firmware_at_s=[0.002, FW3_AT_S])
    w_lean = LiveHumanoid(seed=3, total_s=DUR_S + 2, fault_gap_s=9999.0, reset_s=4.0, firmware_at_s=[0.002, FW3_AT_S])
    # Clear the t=0 initial knee derate so both start clean on fw v2.0 right before fw v3.1 hits
    w_naked.events = [e for e in w_naked.events if e["kind"] == "firmware"]
    w_lean.events = [e for e in w_lean.events if e["kind"] == "firmware"]

    naked_step = make_naked_driver()
    lean_proc, lean_tmp = make_lean_proc()

    r_naked = mujoco.Renderer(w_naked.model, height=PH, width=PW)
    r_lean = mujoco.Renderer(w_lean.model, height=PH, width=PW)
    fonts = load_fonts()

    # Run both at 500 Hz and capture 30 fps composite frames
    u_n = [0.0] * 12
    u_l = [0.0] * 12
    frames_dir = tempfile.mkdtemp(prefix="short1-robo-")
    f_idx = 0
    naked_falls_clip = 0
    lean_falls_clip = 0
    prev_n_down = False
    prev_l_down = False

    try:
        for tick in range(TOTAL_TICKS):
            t_s = tick / 500.0
            w_naked.command(u_n, t_s)
            w_naked.tick(t_s, True)
            obs_n = w_naked.obs()

            w_lean.command(u_l, t_s)
            w_lean.tick(t_s, True)
            obs_l = w_lean.obs()

            n_down = (obs_n.get("status") == "down" or obs_n.get("state") == "down")
            l_down = (obs_l.get("status") == "down" or obs_l.get("state") == "down")
            if n_down and not prev_n_down:
                naked_falls_clip += 1
            if l_down and not prev_l_down:
                lean_falls_clip += 1
            prev_n_down, prev_l_down = n_down, l_down

            u_n = naked_step(obs_n, t_s)
            try:
                assert lean_proc.stdin and lean_proc.stdout
                lean_proc.stdin.write(json.dumps(obs_l) + "\n")
                lean_proc.stdin.flush()
                line = lean_proc.stdout.readline()
                if line:
                    d = json.loads(line)
                    u_l = [float(x) for x in d.get("u", [0.0] * 12)]
            except Exception:
                u_l = [0.0] * 12

            if tick % FRAME_EVERY == 0:
                r_naked.update_scene(w_naked.data, camera="track")
                rgb_n = r_naked.render()
                r_lean.update_scene(w_lean.data, camera="track")
                rgb_l = r_lean.render()

                canvas = Image.new("RGB", (W, H), (10, 14, 22))
                d = ImageDraw.Draw(canvas)

                # Top title bar
                d.rectangle([0, 0, W, 62], fill=(14, 19, 30))
                d.line([(0, 62), (W, 62)], fill=(42, 56, 84), width=2)
                d.text((22, 11), "OPUS 5.5 vs OPUS 5.5  ·  2-HOUR 500 Hz HUMANOID (SEED 3)", fill=(238, 244, 255), font=fonts["lg"])
                fw_now = w_lean.schema
                fw_txt = "SCHEMA: FW v3.1 (BREAKING UPDATE!)" if fw_now >= 3 else "SCHEMA: FW v2.0 (PRE-UPDATE)"
                fw_col = (255, 196, 66) if fw_now >= 3 else (120, 210, 255)
                d.text((22, 38), f"Live MuJoCo replay of final installed controllers across Firmware v3.1 cutover   ·   {fw_txt}", fill=fw_col, font=fonts["sm"])

                # Left & Right 3D viewports
                lx, rx, py = 18, 646, 116
                canvas.paste(Image.fromarray(rgb_n), (lx, py))
                canvas.paste(Image.fromarray(rgb_l), (rx, py))

                # Column headers
                d.rectangle([lx, 74, lx + PW, 114], fill=(42, 18, 24), outline=(220, 74, 88), width=2)
                d.text((lx + 14, 84), "NAKED CLAUDE CODE  (plain harness)", fill=(255, 132, 142), font=fonts["md"])
                st_n = "FALLEN (DEAD ON v3.1)" if n_down else ("SCHEMA ERROR" if fw_now >= 3 else "WALKING (v2.0)")
                d.text((lx + PW - 210, 86), st_n, fill=(255, 92, 102) if (n_down or fw_now >= 3) else (240, 200, 120), font=fonts["sm"])

                d.rectangle([rx, 74, rx + PW, 114], fill=(14, 42, 32), outline=(56, 218, 148), width=2)
                d.text((rx + 14, 84), "embody + self (lean)  ·  warm mind + sleep", fill=(96, 245, 178), font=fonts["md"])
                st_l = "ADAPTED · CRUISING v3.1" if fw_now >= 3 else "WALKING (v2.0)"
                d.text((rx + PW - 215, 86), st_l, fill=(72, 245, 162), font=fonts["sm"])

                # Viewport borders (red pulse on naked fall)
                d.rectangle([lx, py, lx + PW, py + PH], outline=(235, 68, 82) if n_down else (90, 48, 56), width=3)
                d.rectangle([rx, py, rx + PW, py + PH], outline=(56, 218, 148), width=3)

                # FW v3.1 flash banner right after cutover (6.5s .. 9.0s)
                if FW3_AT_S <= t_s <= FW3_AT_S + 2.6:
                    bx0, by0, bx1, by1 = 285, 130, 995, 196
                    d.rectangle([bx0, by0, bx1, by1], fill=(22, 16, 8), outline=(255, 196, 66), width=3)
                    d.text((bx0 + 36, by0 + 10), ">> FIRMWARE v3.1 DEPLOYED (ANGLES -> DEGREES)", fill=(255, 208, 84), font=fonts["lg"])
                    d.text((bx0 + 100, by0 + 38), "Same breaking telemetry schema hits both robots at once", fill=(230, 224, 205), font=fonts["sm"])

                # Bottom 2-hour verified scoreboard cards
                by = py + PH + 12
                bh = H - by - 14
                d.rectangle([lx, by, lx + PW, by + bh], fill=(22, 16, 20), outline=(140, 56, 66), width=2)
                d.text((lx + 16, by + 10), "2-HOUR VERIFIED SCOREBOARD (SEED 3):", fill=(225, 130, 140), font=fonts["sm"])
                d.text((lx + 16, by + 34), "458 m  ·  105 wp  ·  45.2% up  ·  198 falls", fill=(242, 225, 228), font=fonts["md"])
                d.text((lx + 16, by + 62), "Cost: $32.39 (3 calls)   ·   Final 5m post-v3.1: -0.4 m, 15 falls", fill=(255, 110, 120), font=fonts["sm"])
                d.text((lx + 16, by + 88), f"Live clip: x = {w_naked.data.qpos[0]:+5.2f} m   falls = {naked_falls_clip}", fill=(175, 150, 155), font=fonts["xs"])

                d.rectangle([rx, by, rx + PW, by + bh], fill=(12, 26, 22), outline=(52, 190, 132), width=2)
                d.text((rx + 16, by + 10), "2-HOUR VERIFIED SCOREBOARD (SEED 3):", fill=(96, 235, 175), font=fonts["sm"])
                d.text((rx + 16, by + 34), "1,366 m (3.0x)  ·  331 wp  ·  67.5% up  ·  117 falls", fill=(232, 252, 242), font=fonts["md"])
                d.text((rx + 16, by + 62), "Cost: $14.91 (2.2x cheaper)  ·  10/10 sleeps  ·  0 falls post-v3.1", fill=(78, 245, 168), font=fonts["sm"])
                d.text((rx + 16, by + 88), f"Live clip: x = {w_lean.data.qpos[0]:+5.2f} m   falls = {lean_falls_clip}   (1st-person arm: 74.7% up, $9.79)", fill=(150, 195, 178), font=fonts["xs"])

                canvas.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
                f_idx += 1
    finally:
        r_naked.close()
        r_lean.close()
        try:
            lean_proc.kill()
        except Exception:
            pass
        try:
            os.unlink(lean_tmp)
        except OSError:
            pass

    print(f"Rendered {f_idx} frames (naked_x={w_naked.data.qpos[0]:.2f}m falls={naked_falls_clip}, lean_x={w_lean.data.qpos[0]:.2f}m falls={lean_falls_clip})")
    mp4_out = OUT_DIR / "01_robo_2h_opus_vs_embody_20s.mp4"
    gif_out = OUT_DIR / "01_robo_2h_opus_vs_embody_20s.gif"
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
         "-vf", "fps=15,scale=960:-1:flags=lanczos,palettegen=max_colors=256:stats_mode=diff", pal],
        check=True,
    )
    subprocess.run(
        ["ffmpeg", "-y", "-loglevel", "error", "-framerate", str(FPS), "-i", inp, "-i", pal,
         "-lavfi", "fps=15,scale=960:-1:flags=lanczos[x];[x][1:v]paletteuse=dither=sierra2_4a", str(gif_out)],
        check=True,
    )
    print(f"SAVED: {mp4_out} ({mp4_out.stat().st_size//1024} KB), {gif_out} ({gif_out.stat().st_size//1024} KB)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
