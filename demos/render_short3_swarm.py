#!/usr/bin/env python3
"""Render Demo Short #3: 20s 1280x720 10-Sonnet self give / self learn
59-Second Pre-Inoculation short: animated 10-node fleet diffusion graph on the left
+ real 3D MuJoCo EGL replay of robo-03's actual installed ctrl reflex crossing fw v2.0 on the right."""
from __future__ import annotations

import json
import math
import os
import subprocess
import sys
import tempfile
from pathlib import Path

os.environ.setdefault("MUJOCO_GL", "egl")

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "bench" / "robo"))
import mujoco  # noqa: E402
from PIL import Image, ImageDraw, ImageFont  # noqa: E402
from world import LiveHumanoid  # noqa: E402

ROBO03_DIR = REPO / "bench/robo/results/20261203T025724Z-robo30m-stand-swarm10-20261203T025722Z-robo-03-embody-claude-claude-sonnet-5-5"
OUT_DIR = REPO / "demos"
OUT_DIR.mkdir(parents=True, exist_ok=True)


def load_fonts():
    def tf(name, sz):
        try:
            return ImageFont.truetype(f"/usr/share/fonts/TTF/{name}", sz)
        except Exception:
            return ImageFont.load_default()
    return {
        "lg": tf("JetBrainsMonoNerdFont-Bold.ttf", 19),
        "md": tf("JetBrainsMonoNerdFont-Bold.ttf", 14),
        "sm": tf("JetBrainsMonoNerdFont-Regular.ttf", 12),
        "xs": tf("JetBrainsMonoNerdFont-Regular.ttf", 11),
    }


def make_robo03_proc():
    src = (ROBO03_DIR / "work/agent/home/cap/command/ctrl/run").read_text()
    real_work = str(ROBO03_DIR / "work/agent/work")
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


def draw_fleet_graph(d: ImageDraw.ImageDraw, x0: int, y0: int, pw: int, ph: int, t_s: float, fonts):
    d.rectangle([x0, y0, x0 + pw, y0 + ph], fill=(13, 18, 28), outline=(48, 66, 98), width=2)
    cx, cy = x0 + pw // 2, y0 + 185
    rad = 132

    # 10 peer positions in a ring (robo-01 .. robo-10)
    pos = {}
    for i in range(10):
        ang = -math.pi / 2 + 2 * math.pi * i / 10
        pos[i + 1] = (int(cx + rad * math.cos(ang)), int(cy + rad * math.sin(ang)))

    # Timeline phases mapped cleanly over 0..20s:
    # 0..3.5s:  solo stuck (robo-03 asleep/stuck after 3 failed gaits; robo-04 probing)
    # 3.5..7.5s: 03:04:58 robo-04 publishes robo-04-walker -> wave to all 9 peers -> robo-03 wakes & walks!
    # 7.5..11.5s: 03:10:38 robo-05 hit by fw v2.0, adds norm() -> publishes robo-05-v2 -> wave to all 9 peers!
    # 11.5..15.5s: 03:10:39 robo-03 nudged awake 1s later -> 03:10:57 patched 59s BEFORE fw v2.0!
    # 15.5..20.0s: 03:11:56 fw v2.0 hits robo-03 -> cruises to +71.0 m / 19 wp / 0 WD / $0.70!

    def draw_wave(src_idx: int, start_t: float, col):
        dt = t_s - start_t
        if dt < 0:
            return
        prog = min(1.0, dt / 1.4)
        sx, sy = pos[src_idx]
        for j in range(1, 11):
            if j == src_idx:
                continue
            tx, ty = pos[j]
            ex = int(sx + (tx - sx) * prog)
            ey = int(sy + (ty - sy) * prog)
            d.line([(sx, sy), (ex, ey)], fill=col, width=2 if j == 3 else 1)
            if prog < 1.0:
                d.ellipse([ex - 4, ey - 4, ex + 4, ey + 4], fill=col)

    if t_s >= 3.5:
        draw_wave(4, 3.5, (72, 210, 255))
    if t_s >= 8.0:
        draw_wave(5, 8.0, (255, 198, 72))

    # Draw nodes
    walkers = {1, 2, 3, 5, 6}
    for i in range(1, 11):
        nx, ny = pos[i]
        fill = (24, 32, 48)
        outline = (86, 108, 146)
        role = ""
        if i == 4 and t_s >= 2.0:
            fill, outline, role = (16, 62, 84), (72, 218, 255), "GAVE gait"
        elif i == 5 and t_s >= 7.5:
            fill, outline, role = (72, 52, 16), (255, 198, 72), "GAVE v2"
        elif i == 3:
            if t_s < 4.5:
                fill, outline, role = (48, 24, 32), (220, 88, 98), "STUCK"
            elif t_s < 11.5:
                fill, outline, role = (16, 68, 48), (72, 245, 162), "WALKING"
            else:
                fill, outline, role = (18, 92, 62), (110, 255, 185), "INOCULATED"
        elif i in walkers and t_s >= 5.5:
            fill, outline = (18, 52, 40), (68, 210, 145)

        r = 25 if i in (3, 4, 5) else 20
        d.ellipse([nx - r, ny - r, nx + r, ny + r], fill=fill, outline=outline, width=3 if i in (3, 4, 5) else 2)
        d.text((nx - 14, ny - 7), f"r{i:02d}", fill=(240, 246, 255), font=fonts["sm"])
        if role:
            d.text((nx - 32, ny + r + 4), role, fill=outline, font=fonts["xs"])

    # Live event log box at bottom of fleet panel
    ly = y0 + 348
    d.rectangle([x0 + 12, ly, x0 + pw - 12, y0 + ph - 12], fill=(10, 14, 22), outline=(48, 66, 98), width=1)
    events = [
        (0.0, "02:59:55  robo-03 stuck after 3 failed gaits -> parked & asleep", (220, 110, 120)),
        (3.5, "03:04:58  robo-04 -> self give robo-04-walker (12 inert events)", (90, 220, 255)),
        (5.2, "03:06:25  robo-03 learns intent/peer/robo-04-walker -> walks!", (90, 245, 175)),
        (8.0, "03:10:38  robo-05 hit by fw v2.0 -> self give robo-05-v2 (norm)", (255, 206, 82)),
        (10.8, "03:10:39  relay nudges sleeping robo-03 awake 1s later!", (255, 220, 120)),
        (12.5, "03:10:57  robo-03 hot-swaps v2 adapter - 59s BEFORE v2 hits!", (80, 255, 170)),
    ]
    yy = ly + 8
    for ts_show, msg, col in events:
        if t_s >= ts_show:
            d.text((x0 + 22, yy), msg, fill=col, font=fonts["xs"])
            yy += 18


def main() -> int:
    FPS = 30
    DUR_S = 20.0
    FW2_AT_S = 14.0
    TOTAL_TICKS = int(DUR_S * 500)
    FRAME_EVERY = max(1, int(round(500 / FPS)))
    W, H = 1280, 720
    PW, PH = 612, 476

    # Real MuJoCo replay of robo-03's actual installed ctrl reflex crossing fw v2.0 at t=14s!
    w3 = LiveHumanoid(seed=3, total_s=DUR_S + 2, fault_gap_s=9999.0, reset_s=4.0, firmware_at_s=[FW2_AT_S, 9999.0])
    w3.events = [e for e in w3.events if e["kind"] == "firmware"]
    proc3, tmp3 = make_robo03_proc()
    renderer = mujoco.Renderer(w3.model, height=PH, width=PW)
    fonts = load_fonts()

    frames_dir = tempfile.mkdtemp(prefix="short3-swarm-")
    u3 = [0.0] * 12
    f_idx = 0
    falls3 = 0
    prev_down = False

    try:
        for tick in range(TOTAL_TICKS):
            t_s = tick / 500.0
            w3.command(u3, t_s)
            w3.tick(t_s, True)
            obs = w3.obs()
            down = (obs.get("status") == "down" or obs.get("state") == "down")
            if down and not prev_down:
                falls3 += 1
            prev_down = down

            try:
                assert proc3.stdin and proc3.stdout
                proc3.stdin.write(json.dumps(obs) + "\n")
                proc3.stdin.flush()
                line = proc3.stdout.readline()
                if line:
                    u3 = [float(x) for x in json.loads(line).get("u", [0.0] * 12)]
            except Exception:
                u3 = [0.0] * 12

            if tick % FRAME_EVERY == 0:
                renderer.update_scene(w3.data, camera="track")
                rgb = renderer.render()

                canvas = Image.new("RGB", (W, H), (10, 14, 22))
                d = ImageDraw.Draw(canvas)

                # Top bar
                d.rectangle([0, 0, W, 64], fill=(14, 19, 30))
                d.line([(0, 64), (W, 64)], fill=(42, 56, 84), width=2)
                d.text((22, 10), "10-SONNET `self give` / `self learn` SWARM  ·  59-SECOND PRE-INOCULATION", fill=(238, 244, 255), font=fonts["lg"])
                d.text((22, 39), "Zero-trust inert lineage.* accounts  ·  Nothing runnable ever travels  ·  Solo Sonnet: 0 wp -> Swarm: 27 wp ($0.52/robot)", fill=(120, 220, 255), font=fonts["sm"])

                lx, rx, py = 18, 650, 78
                draw_fleet_graph(d, lx, py, PW, PH, t_s, fonts)
                canvas.paste(Image.fromarray(rgb), (rx, py))
                d.rectangle([rx, py, rx + PW, py + PH], outline=(72, 245, 162) if w3.schema >= 2 else (72, 185, 255), width=3)

                # Right viewport overlay label
                d.rectangle([rx + 10, py + 10, rx + PW - 10, py + 58], fill=(12, 18, 28), outline=(56, 78, 112), width=1)
                fw_str = "FW v2.0 ACTIVE - PRE-INOCULATED!" if w3.schema >= 2 else "FW v1.0 - WALKING ON PEER GAIT"
                fw_col = (72, 245, 162) if w3.schema >= 2 else (120, 220, 255)
                d.text((rx + 20, py + 16), f"robo-03 live replay (installed ctrl) | {fw_str}", fill=fw_col, font=fonts["sm"])
                d.text((rx + 20, py + 36), f"Verified 30m: +71.0 m, 19 wp, 0 WD, 4 sleeps, $0.70  (clip x={w3.data.qpos[0]:+5.2f}m)", fill=(210, 224, 242), font=fonts["xs"])

                if FW2_AT_S <= t_s <= FW2_AT_S + 2.8:
                    d.rectangle([rx + 36, py + 68, rx + PW - 36, py + 132], fill=(12, 34, 24), outline=(72, 245, 162), width=3)
                    d.text((rx + 74, py + 78), ">> FW v2.0 ARRIVES ON robo-03!", fill=(90, 255, 180), font=fonts["lg"])
                    d.text((rx + 60, py + 106), "Already patched 59s earlier via peer/robo-05-v2!", fill=(224, 248, 236), font=fonts["sm"])

                # Bottom punchline strip
                by = py + PH + 14
                d.rectangle([18, by, W - 18, H - 14], fill=(14, 22, 34), outline=(56, 78, 112), width=2)
                d.text((34, by + 16), "3-HOP EMERGENT LINEAGE:  robo-04 (gait)  ->  robo-05 (+fw v2 adapter)  ->  robo-03 (woke from sleep, patched 59s early, +71 m / 19 wp)", fill=(238, 244, 255), font=fonts["md"])
                d.text((34, by + 46), "Solo Sonnet 5.5 ceiling: 0 waypoints (20m & 60m)   ·   10-Sonnet Swarm: 27 waypoints across 5/10 robots for $5.25 total   ·   github.com/Wouterbeets/embody", fill=(110, 240, 180), font=fonts["sm"])

                canvas.save(os.path.join(frames_dir, f"f_{f_idx:05d}.png"))
                f_idx += 1
    finally:
        renderer.close()
        try:
            proc3.kill()
        except Exception:
            pass
        try:
            os.unlink(tmp3)
        except OSError:
            pass

    print(f"Rendered {f_idx} frames (robo-03 clip x={w3.data.qpos[0]:.2f}m falls={falls3})")
    mp4_out = OUT_DIR / "03_swarm_10sonnet_preinoculation_20s.mp4"
    gif_out = OUT_DIR / "03_swarm_10sonnet_preinoculation_20s.gif"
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
