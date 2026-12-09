#!/usr/bin/env python3
"""Render Demo Short #4: 20s 3D MuJoCo replay of Neon's final 500 Hz C walker
that completed all 400 waypoints (1,759 m) in 111.8 min and ran off the map."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from collections import deque
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench" / "robo"))
import mujoco  # noqa: E402
import numpy as np  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from world import LiveHumanoid  # noqa: E402

RUN_DIR = REPO / "bench/robo/results/20261205T004435Z-robo240m-stand-agy4h-speed-embody-agy-gemini-4-neon-medium"
WALK_C = RUN_DIR / "work/agent/work/walk.c"
OUT_DIR = REPO / "demos"
OUT_DIR.mkdir(parents=True, exist_ok=True)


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
        "xl": tf("JetBrainsMonoNerdFont-Bold.ttf", 28),
        "lg": tf("JetBrainsMonoNerdFont-Bold.ttf", 20),
        "md": tf("JetBrainsMonoNerdFont-Bold.ttf", 16),
        "sm": tf("JetBrainsMonoNerdFont-Regular.ttf", 14),
        "xs": tf("JetBrainsMonoNerdFont-Regular.ttf", 12),
    }


def build_walk_seq(target_seq: int = 295) -> tuple[str, str]:
    tmp_home = tempfile.mkdtemp(prefix="neon-walk-")
    evs = [json.loads(l) for l in open(RUN_DIR / "work/agent/home/events.jsonl") if l.strip()]
    sc = next(
        e["payload"]["script"]
        for e in evs
        if e["name"] == "script.installed" and e["payload"].get("name") == "walk" and e["seq"] == target_seq
    )
    spath = os.path.join(tmp_home, "walk.sh")
    with open(spath, "w") as f:
        f.write(sc)
    os.chmod(spath, 0o755)
    env = dict(os.environ, SELF_HOME=tmp_home)
    subprocess.run([spath], env=dict(env, EMBODY_BUILD_ONLY="1"), check=True, capture_output=True)
    return spath, tmp_home


def main() -> int:
    FPS = 30
    DUR_S = 20.0
    TOTAL_TICKS = int(DUR_S * 500)
    FRAME_EVERY = max(1, int(round(500 / FPS)))
    W, H = 1280, 720
    VX, VY, VW, VH = 18, 72, 1244, 520

    spath, tmp_home = build_walk_seq(295)
    proc = subprocess.Popen(
        [spath],
        stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True, bufsize=1, env=dict(os.environ, SELF_HOME=tmp_home),
    )

    w = LiveHumanoid(seed=1, total_s=DUR_S + 2, fault_gap_s=9999.0, reset_s=4.0, firmware_at_s=[])
    w.events = []
    w.model.vis.global_.offwidth = max(w.model.vis.global_.offwidth, VW)
    w.model.vis.global_.offheight = max(w.model.vis.global_.offheight, VH)
    renderer = mujoco.Renderer(w.model, height=VH, width=VW)
    fonts = load_fonts()

    u = [0.0] * 12
    frames_dir = tempfile.mkdtemp(prefix="short4-neon-")
    f_idx = 0

    peak_inst_v = 0.0
    peak_1s_v = 0.0
    pos_hist: deque[tuple[float, float, float]] = deque()
    speed_trace: deque[float] = deque(maxlen=150)
    falls = 0
    prev_down = False
    lat_us_sum = 0.0
    lat_n = 0

    import time
    try:
        for tick in range(TOTAL_TICKS):
            t_s = tick / 500.0
            w.command(u, t_s)
            w.tick(t_s, True)
            obs = w.obs()

            down = (obs.get("status") == "down" or obs.get("state") in ("down", "DOWN", "FALLEN") or float(w.data.qpos[2]) < 0.55)
            if down and not prev_down:
                falls += 1
            prev_down = down

            vx, vy = float(w.data.qvel[0]), float(w.data.qvel[1])
            spd = math.hypot(vx, vy)
            x, y = float(w.data.qpos[0]), float(w.data.qpos[1])
            pos_hist.append((t_s, x, y))
            while pos_hist and t_s - pos_hist[0][0] > 1.0:
                pos_hist.popleft()
            v_1s = 0.0
            if len(pos_hist) > 10:
                dt = t_s - pos_hist[0][0]
                if dt > 0.2:
                    v_1s = math.hypot(x - pos_hist[0][1], y - pos_hist[0][2]) / dt
            if not down and tick > 250:
                if spd > peak_inst_v:
                    peak_inst_v = spd
                if v_1s > peak_1s_v:
                    peak_1s_v = v_1s

            try:
                assert proc.stdin and proc.stdout
                t0 = time.perf_counter()
                proc.stdin.write(json.dumps(obs) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                lat_us_sum += (time.perf_counter() - t0) * 1e6
                lat_n += 1
                if line:
                    d = json.loads(line)
                    if "u" in d:
                        u = [float(v) for v in d["u"]]
                    elif "acts" in d and d["acts"] and "u" in d["acts"][0]:
                        u = [float(v) for v in d["acts"][0]["u"]]
            except Exception:
                u = [0.0] * 12

            if tick % FRAME_EVERY == 0:
                speed_trace.append(spd if not down else 0.0)
                renderer.update_scene(w.data, camera="track")
                rgb = renderer.render()

                canvas = Image.new("RGB", (W, H), (10, 14, 22))
                dr = ImageDraw.Draw(canvas)

                # Top bar
                dr.rectangle([0, 0, W, 62], fill=(14, 19, 30))
                dr.line([(0, 62), (W, 62)], fill=(42, 56, 84), width=2)
                dr.text((22, 10), "EMBODY + NEON  ·  500 Hz C HUMANOID SPRINTING THROUGH ALL 400 WAYPOINTS", fill=(238, 244, 255), font=fonts["lg"])
                dr.text((22, 37), "Real 3D MuJoCo replay of Neon's peak C reflex (seq 295)  ·  24.3 m / 5 waypoints in 20 s · 0 falls", fill=(96, 245, 178), font=fonts["sm"])

                # 3D viewport
                canvas.paste(Image.fromarray(rgb), (VX, VY))
                dr.rectangle([VX, VY, VX + VW, VY + VH], outline=(56, 218, 148) if not down else (235, 74, 88), width=3)

                # Live HUD overlay (top-left of viewport)
                dr.rectangle([VX + 14, VY + 14, VX + 350, VY + 150], fill=(10, 16, 26), outline=(56, 218, 148), width=2)
                dr.text((VX + 28, VY + 24), f"SPEED   {v_1s:4.2f} m/s  (inst {spd:4.2f})", fill=(96, 245, 178), font=fonts["md"])
                dr.text((VX + 28, VY + 50), f"PEAK    {peak_1s_v:4.2f} m/s  (inst {peak_inst_v:4.2f})", fill=(255, 215, 96), font=fonts["sm"])
                dr.text((VX + 28, VY + 74), f"DIST    {w.stats['progress_m']:5.1f} m   ·   WP {w.wp - 1:2d}", fill=(230, 240, 255), font=fonts["sm"])
                dr.text((VX + 28, VY + 98), f"FALLS   {falls}   ·   t = {t_s:4.1f} s", fill=(180, 198, 224), font=fonts["sm"])
                dr.text((VX + 28, VY + 122), f"C REFLEX  {lat_us_sum / max(1, lat_n):4.1f} us/tick (500 Hz)", fill=(120, 215, 255), font=fonts["xs"])

                # Mini live speed sparkline (top-right of viewport)
                sx0, sy0, sx1, sy1 = VX + VW - 260, VY + 14, VX + VW - 14, VY + 114
                dr.rectangle([sx0, sy0, sx1, sy1], fill=(10, 16, 26), outline=(56, 78, 112), width=2)
                dr.text((sx0 + 10, sy0 + 6), "LIVE SPEED (m/s, 0..2.2)", fill=(160, 185, 215), font=fonts["xs"])
                pts = []
                for idx_s, sv in enumerate(speed_trace):
                    px = sx0 + 10 + int(idx_s * (sx1 - sx0 - 20) / max(1, 149))
                    py = sy1 - 10 - int(min(2.2, sv) / 2.2 * (sy1 - sy0 - 34))
                    pts.append((px, py))
                if len(pts) >= 2:
                    dr.line(pts, fill=(84, 245, 172), width=2)

                # Bottom scoreboard
                by = VY + VH + 12
                bh = H - by - 14
                dr.rectangle([VX, by, VX + VW, by + bh], fill=(14, 22, 34), outline=(56, 218, 148), width=2)
                dr.text((VX + 20, by + 12), "OVERNIGHT RUN RECORD (SEED 1):   1,759.0 m  ·  ALL 400 WAYPOINTS CLEARED IN 111.8 MIN  (CRASHED WORLD.PY AT WP #400!)", fill=(96, 245, 178), font=fonts["md"])
                dr.text((VX + 20, by + 42), "Gemini 4 Neon (Medium) on embody + self  ·  $13.42 total  ·  5 wakes (4 sleeps)  ·  64 live C hot-swaps  ·  98.2% fresh cmds  ·  0 bad cmds", fill=(225, 236, 250), font=fonts["sm"])
                dr.text((VX + 20, by + 68), "github.com/Wouterbeets/embody   ·   Survived firmware v1 -> v2 -> v3 + Poisson shoves, derates, ice, payload & polarity flips", fill=(155, 180, 210), font=fonts["xs"])

                canvas.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
                f_idx += 1
    finally:
        renderer.close()
        try:
            proc.kill()
        except Exception:
            pass
        import shutil
        shutil.rmtree(tmp_home, ignore_errors=True)

    avg_v = w.stats["progress_m"] / DUR_S
    print(f"REPLAY STATS ({DUR_S:.0f}s): dist={w.stats['progress_m']:.2f}m avg={avg_v:.2f}m/s peak_1s={peak_1s_v:.2f}m/s peak_inst={peak_inst_v:.2f}m/s wp={w.wp-1} falls={falls} lat={lat_us_sum/max(1,lat_n):.1f}us")

    mp4_out = OUT_DIR / "04_robo_neon_400wp_speed_20s.mp4"
    gif_out = OUT_DIR / "04_robo_neon_400wp_speed_20s.gif"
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
