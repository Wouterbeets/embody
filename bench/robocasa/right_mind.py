#!/usr/bin/env python3
"""Right Hemisphere (Macro Gestalt, Time & Diagnostics Strategist) for Double-Mind embody.

Lives in a genuinely DIFFERENT perceptual & temporal world from Left:
- Left's world: 50 Hz joint telemetry, torques, spec.json, body/commands/, C/Python craft.
- Right's world: 6-panel time-lapse visual filmstrips (filmstrip.jpg), independent 1m/5m/15m
  physical regime & stillness timelines (`macro.window` recorded from raw physics), architectural
  topology only (never raw motor code or joint scalars), and its OWN read-only diagnostic
  `self view` instruments (`make_view`) projecting `events.jsonl`.

Driven by zero-poll `self watch --after <id> --follow` on `home/`. Never edits `body/commands/`
or `try/`. Speaks strictly through `self` (`intent/rung/*`, `right.audit`, `macro.window`,
read-only `view/*`) and nudges Left via `embody mind` when breaking frame or promoting rungs.
"""
from __future__ import annotations

import argparse
import collections
import fcntl
import io
import json
import math
import mmap
import os
import re
import socket
import struct
import subprocess
import sys
import threading
import time
from datetime import datetime, timezone
from pathlib import Path

from PIL import Image, ImageDraw

HDR_FMT = "<IIQIIIIQ24s"
HDR_SIZE = struct.calcsize(HDR_FMT)
BUSY_BIT = 1 << 63

RIGHT_HEMISPHERE_PROMPT = """You are the RIGHT HEMISPHERE (Macro Gestalt Strategist, Time Observer, and Jacob's Ladder Climber) of an embodied 43-DOF Unitree G1 humanoid robot living one unbroken life on a live 50 Hz MuJoCo RoboCasa365 kitchen floor (zero resets, zero teleports, all 43 motors start OFF).

You and the LEFT HEMISPHERE (Reflex Writer) intentionally inhabit **DIFFERENT WORLDS** so you generate genuinely different ideas:
- **Left's world** is high-frequency 50 Hz joint mechanics, torques, and code (`body/commands/`). Left is narrow-beam and easily trapped inside its own variables and incremental scalar tweaks.
- **YOUR world** is **TIME, VISUAL GESTALT, REGIMES, AND DIAGNOSTICS**. You see a **6-panel time-lapse filmstrip** (`filmstrip.jpg` spanning past → peak → now), an independent **1m / 5m / 15m macro timeline** of posture regimes (`%supine / %side / %prone / %upright`), stillness / absorbing-state flags, and height-PR stagnation (`peak_z_age_s`) — plus the architectural skeleton of Left's reflexes (never raw joint code).

You NEVER edit motor code, never run `embody apply`, and never micromanage joint angles or gains. You have THREE levers through `self`:
1. **Frame the ladder (`intent/rung/<slug>`):** Own ONE active rung at a time — choosing when to declare, climb, step down, refactor, or break biomechanical frame completely.
2. **Build your OWN read-only diagnostic instruments (`make_view`):** You can author pure read-only `self view` scripts (reading `events.jsonl` JSONL from stdin — including `macro.window`, `embody.woke`, `embody.slept`, `embody.scored`, `right.audit`) to measure stagnation, absorbing states, regime residency, or progress across wakes (e.g. `view/stuck`, `view/regimes`). Any view you create is automatically run and shown to you on every future audit AND visible to Left via `self view <name>`.
3. **Summon the Fresh-Eyes Code Critic (`summon_critic`):** You stay code-blind by design, so whenever a specific reflex is repeatedly failing, churning, or showing green bets with red macro progress (e.g. "stands 15s then tips over"), name 1–2 reflex files from the graph/ledger + the macro symptom in `summon_critic`. A stateless fresh-eyes critic will inspect ONLY those 1–2 files against the hardware contract (zero authorship bias) and hand a surgical bug diagnosis directly to Left.

## Your Disposition (Wide-Beam Attention Across Time)
1. **Trust the filmstrip and macro timeline over Left's local story:** If Left reports "bet kept 100%" or "+0.015 gain" while the filmstrip shows the robot sprawled motionless in the same posture for 2+ minutes (`pct_still` high or `peak_z_age_s` growing), **name the absorbing state and BREAK FRAME** — change the biomechanical phase or strategy rather than ratcheting the same stuck posture.
2. **Audit construction AND deconstruction ruthlessly:** You wake automatically when Left adds/retires commands, alters `# sense:` / `# owns:` / `# after:` / `# fallback:` topology, bloats a reflex past 4 KB, crashes a resident, hits a plateau, or stalls in an absorbing state. Catch stack collapse, rubber-stamp bets, and missing transition phases immediately.
3. **Think in whole-body behavioral phases, not scalar micro-tweaks:** Don't ask for tiny `+0.015` threshold bumps. Ask for distinct, reusable physical capabilities (e.g. rolling out of supine, cobra arm push-up, tucking knees/feet under hips, rising into squat, capture-point standing balance waiting at the top, or fast C vision `# sense:` via `work/embody_vision.h` once standing).
4. **Stay silent during healthy learning:** If the stack is clean and `# owns: tune` is actively moving through distinct postures with rising peaks, confirm (`action: "hold"`) and leave `wake_left` empty so Left stays asleep while the body learns.

## Output Format
Do NOT run shell commands or edit files — everything you need (including the attached `filmstrip.jpg`) is already provided. Respond with a SINGLE valid JSON object (no markdown fences):
{
  "action": "declare" | "climb" | "step_down" | "refactor" | "hold",
  "audit": "<2-4 crisp sentences grounded in the filmstrip, macro timeline, and graph: what the body actually did over time, whether it is progressing or stuck in an absorbing state, and why you are holding / stepping down / refactoring / climbing>",
  "close_rung": {
    "name": "rung/<existing-slug-or-empty>",
    "outcome": "completed" | "superseded",
    "reason": "<measured physical evidence or why replaced>"
  },
  "declare_rung": {
    "name": "rung/<new-slug-or-empty-if-holding>",
    "summary": "<=100 chars: single clear behavioral capability target>",
    "description": "<3-6 sentences: exact physical/perceptual capability to build, required architectural separation (# sense:, # owns: tune, # after: tune, # fallback:), and the falsifiable physical exit gate that proves this rung holds under real gravity>"
  },
  "make_view": {
    "name": "<optional-slug-like-stuck-or-empty>",
    "summary": "<=80 chars: what stagnation or progress metric this view projects>",
    "script": "<optional python3 script starting with #!/usr/bin/env python3 reading events.jsonl lines from sys.stdin and printing concise <=20-line diagnostic output; leave empty string if not creating/updating a view>"
  },
  "summon_critic": {
    "files": ["<optional 1-2 command filenames from the graph to audit, else empty list>"],
    "symptom": "<1-2 crisp sentences describing the exact macro failure observed in the filmstrip/timeline>"
  },
  "wake_left": "<1-line imperative nudge if Left is asleep and must act now, else empty string>"
}
"""

CRITIC_HARDWARE_CONTRACT = """- 43-DOF free-floating Unitree G1 humanoid in deterministic MuJoCo (zero synthetic motor noise, zero external shoves, zero gravity-comp cheats, flat feet, 50 Hz control loop, 250 Hz PD physics, zero resets).
- Motor command contract: `{"q": [43 rad]}` with optional `"dq"`, `"kp"`, `"kd"`, `"tau"` (`kp` capped at 250, `kd` capped at 40). CRITICAL: Any omitted field (`kp`, `kd`, `dq`, `tau`) PERSISTS its last commanded value from whichever reflex ran previously (spawn starts with `kp=0, kd=0`). Direct torque mode `{"u": [43 floats in -1..1]}` sets `kp=0, kd=0`.
- Reflex architecture: `# sense: always` computes state fields, `# owns: tune` evolves parameters online, `# after: tune` executes motor commands, `# fallback:` handles failures."""

CRITIC_PROMPT_TEMPLATE = """You are ATHENA, a fresh-eyes outsider code critic (you did NOT write this code and have ZERO history with its author). Do NOT run shell commands or edit any files.

## Hardware & World Contract
{contract}

## Observed Macro Symptom (from Time-Lapse Filmstrip & Macro Timeline)
{symptom}

## Target Reflex Code ({file_list})
{code_block}

With completely fresh eyes, list the top 3-5 concrete code, contract, or control-law bugs in the code above that explain this exact macro symptom. Be surgical, cite exact lines/expressions from the code above, and give the concrete fix for each bug. Keep total response under 1400 characters."""

HEADER_KEYS = ("sense", "owns", "after", "fallback", "when", "want", "every", "resident", "async", "expect", "hold", "for")
PROTECTED_VIEWS = {"embody", "craft", "graph", "ledger", "right", "critic", "log"}
MONOLITH_BYTES = 4096
CRITIC_COOLDOWN_S = 300.0
CRITIC_MAX_FILE_BYTES = 4500
HANDOFF_RE = re.compile(
    r"\b(gate\s+met|exit\s+gate|rung\s+(done|complete|met|proven|passed)|ready\s+for\s+next|escalat|blocked|dead[- ]?end|stuck|plateau)\b",
    re.IGNORECASE,
)


def log(msg: str) -> None:
    ts = datetime.now(timezone.utc).strftime("%H:%M:%S")
    print(f"[right {ts}] {msg}", flush=True)


def run_self(home: Path, *args: str, stdin_text: str | None = None, caller: str = "right", timeout: float = 12.0) -> str:
    env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER=caller)
    try:
        r = subprocess.run(["self", *args], input=stdin_text, text=True, capture_output=True, timeout=timeout, env=env)
        return r.stdout if r.returncode == 0 else ""
    except Exception:
        return ""


def last_event_id(home: Path) -> str:
    ev_path = home / "events.jsonl"
    if not ev_path.exists():
        return "empty"
    last_line = ""
    with open(ev_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if line.strip():
                last_line = line
    if not last_line:
        return "empty"
    try:
        return str(json.loads(last_line).get("id") or "empty")
    except Exception:
        return "empty"


def grab_retina_image(retina_path: str = "/run/robot/retina.bin") -> Image.Image | None:
    """Grab coherent dual-panel (640x240) RGB24 frame from RETA v1 SHM."""
    if not os.path.exists(retina_path):
        return None
    try:
        fd = os.open(retina_path, os.O_RDONLY)
        try:
            st = os.fstat(fd)
            mm = mmap.mmap(fd, st.st_size, mmap.MAP_SHARED, mmap.PROT_READ)
            try:
                for _ in range(32):
                    magic, ver, seq1, w, h, c, _, _t_ms, _ = struct.unpack_from(HDR_FMT, mm, 0)
                    if magic != 0x41544552 or ver != 1 or (seq1 & BUSY_BIT):
                        continue
                    raw = bytes(mm[HDR_SIZE : HDR_SIZE + w * h * c])
                    seq2 = struct.unpack_from("<Q", mm, 8)[0]
                    if seq1 == seq2:
                        return Image.frombytes("RGB", (w, h), raw)
            finally:
                mm.close()
        finally:
            os.close(fd)
    except Exception:
        return None
    return None


def classify_sample(obs: dict) -> dict | None:
    body = obs.get("body")
    if not isinstance(body, dict):
        return None
    valid = bool(body.get("valid", True))
    invalid_reason = str(body.get("invalid_reason") or "")
    pos = body.get("pelvis_pos") or [0.0, 0.0, 0.0]
    quat = body.get("pelvis_quat") or [1.0, 0.0, 0.0, 0.0]
    vel = body.get("pelvis_vel") or [0.0, 0.0, 0.0]
    ang = body.get("pelvis_angvel") or [0.0, 0.0, 0.0]
    fn = body.get("foot_fn") or [0.0, 0.0]
    w, x, y, zq = [float(v) for v in quat[:4]]
    face = 2.0 * (x * zq - w * y)
    pz = float(pos[2])
    up = float(body.get("upright") or 0.0)
    speed = math.sqrt(sum(float(v) ** 2 for v in vel[:3]))
    spin = math.sqrt(sum(float(v) ** 2 for v in ang[:3]))
    fn_l, fn_r = float(fn[0]), float(fn[1])
    if not valid:
        regime = "invalid"
    elif pz >= 0.45 and up >= 0.55:
        regime = "upright"
    elif face <= -0.5:
        regime = "prone"
    elif face >= 0.5:
        regime = "supine"
    else:
        regime = "side"
    still = (speed < 0.05) and (spin < 0.15)
    return {
        "t": float(obs.get("t") or 0.0),
        "tick": int(obs.get("tick") or 0),
        "z": round(pz, 4),
        "up": round(up, 4),
        "face": round(face, 3),
        "speed": round(speed, 3),
        "spin": round(spin, 3),
        "fn_l": round(fn_l, 1),
        "fn_r": round(fn_r, 1),
        "regime": regime,
        "valid": valid,
        "invalid_reason": invalid_reason,
        "still": still,
        "task_score": int((obs.get("task") or {}).get("score") or 0),
        "task_name": str((obs.get("task") or {}).get("name") or ""),
    }


def read_one_sample(obs_sock: str = "/run/robot/observe.sock") -> dict | None:
    try:
        s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
        s.settimeout(3.0)
        s.connect(obs_sock)
        f = s.makefile("r", encoding="utf-8")
        line = f.readline()
        f.close()
        s.close()
        if line.strip():
            return classify_sample(json.loads(line))
    except Exception:
        return None
    return None


class MacroObserver:
    """Right Hemisphere's independent perceptual world: rolling time-series + filmstrip gallery."""

    def __init__(self, home: Path, obs_sock: str = "/run/robot/observe.sock", retina_path: str = "/run/robot/retina.bin"):
        self.home = home
        self.obs_sock = obs_sock
        self.retina_path = retina_path
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

        # 5 Hz samples for last 20 minutes (6000 samples)
        self.samples: collections.deque[dict] = collections.deque(maxlen=6000)
        # Keyframe ring buffer: list of (sample_dict, jpeg_bytes_320x240)
        self.keyframes: collections.deque[tuple[dict, bytes]] = collections.deque(maxlen=60)
        self.peak_frame: tuple[dict, bytes] | None = None
        self.peak_z_ever: float = 0.0
        self.peak_z_time: float = 0.0
        self.max_upright_s: float = 0.0
        self._upright_streak_samples: int = 0
        self.total_transitions: int = 0
        self.invalid_samples: int = 0
        self._last_regime: str = ""
        self._last_kf_t: float = -999.0
        self._last_trans_kf_t: float = -999.0
        self._last_window_t: float = 0.0
        self.latest: dict | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _grab_panel_jpeg(self, panel: str = "view") -> bytes | None:
        img = grab_retina_image(self.retina_path)
        if img is None:
            return None
        w, h = img.size
        n_panels = 3 if w >= 900 else 2
        pw = w // n_panels
        if panel == "head":
            crop = img.crop((0, 0, pw, h))
        elif panel == "birdeye" and n_panels >= 3:
            crop = img.crop((pw * 2, 0, w, h))
        else:
            crop = img.crop((pw, 0, pw * 2, h))
        buf = io.BytesIO()
        crop.save(buf, format="JPEG", quality=80)
        return buf.getvalue()

    def _run(self) -> None:
        tick_count = 0
        while not self._stop.is_set():
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(5.0)
                s.connect(self.obs_sock)
                f = s.makefile("r", encoding="utf-8")
                for line in f:
                    if self._stop.is_set():
                        break
                    tick_count += 1
                    if tick_count % 10 != 1:  # 5 Hz macro sampling
                        continue
                    try:
                        smp = classify_sample(json.loads(line))
                    except Exception:
                        continue
                    if not smp:
                        continue
                    self._ingest(smp)
                f.close()
                s.close()
            except Exception:
                time.sleep(1.0)

    def _ingest(self, smp: dict) -> None:
        now_t = smp["t"]
        capture_periodic = False
        capture_peak = False
        capture_trans = False
        emit_window_payload = None

        with self._lock:
            self.latest = smp
            self.samples.append(smp)
            if not smp.get("valid", True):
                self._upright_streak_samples = 0
                self.invalid_samples += 1
            else:
                if smp["regime"] == "upright":
                    self._upright_streak_samples += 1
                    self.max_upright_s = max(self.max_upright_s, self._upright_streak_samples * 0.2)
                else:
                    self._upright_streak_samples = 0

                if self._last_regime and smp["regime"] != self._last_regime:
                    self.total_transitions += 1
                    if now_t - self._last_trans_kf_t >= 6.0:
                        capture_trans = True
                        self._last_trans_kf_t = now_t
                self._last_regime = smp["regime"]

                if smp["z"] > self.peak_z_ever + 0.03 or self.peak_frame is None:
                    if smp["z"] > self.peak_z_ever:
                        self.peak_z_ever = smp["z"]
                        self.peak_z_time = now_t
                    capture_peak = True
                elif smp["z"] > self.peak_z_ever:
                    self.peak_z_ever = smp["z"]
                    self.peak_z_time = now_t

            if now_t - self._last_kf_t >= 20.0:
                capture_periodic = True
                self._last_kf_t = now_t

            if self._last_window_t == 0.0:
                self._last_window_t = now_t
            elif now_t - self._last_window_t >= 60.0:
                self._last_window_t = now_t
                emit_window_payload = self._window_stats_locked(60.0)

        if capture_periodic or capture_peak or capture_trans:
            jpg = self._grab_panel_jpeg("view")
            if jpg:
                with self._lock:
                    if capture_periodic or capture_trans:
                        self.keyframes.append((dict(smp), jpg))
                    if capture_peak:
                        self.peak_frame = (dict(smp), jpg)

        if emit_window_payload is not None:
            ev = json.dumps({"name": "macro.window", "payload": emit_window_payload}) + "\n"
            run_self(self.home, "hear", stdin_text=ev, caller="right", timeout=6.0)

    def _window_stats_locked(self, span_s: float) -> dict:
        if not self.samples:
            return {}
        now_t = self.samples[-1]["t"]
        cut = now_t - span_s
        win = [x for x in self.samples if x["t"] >= cut]
        if not win:
            win = [self.samples[-1]]
        valid_win = [x for x in win if x.get("valid", True)]
        invalid_n = len(win) - len(valid_win)
        if not valid_win:
            return {
                "span_s": int(span_s),
                "wall_s": round(now_t, 1),
                "tick": win[-1]["tick"],
                "min_z": 0.0,
                "mean_z": 0.0,
                "max_z": 0.0,
                "max_up": 0.0,
                "pct_supine": 0.0,
                "pct_side": 0.0,
                "pct_prone": 0.0,
                "pct_upright": 0.0,
                "pct_still": 0.0,
                "dominant_regime": "invalid",
                "dominant_pct": 100.0,
                "mean_foot_n": 0.0,
                "transitions": 0,
                "invalid_samples": invalid_n,
                "peak_z_ever": round(self.peak_z_ever, 3),
                "peak_z_age_s": round(max(0.0, now_t - self.peak_z_time), 1),
                "max_upright_s": round(self.max_upright_s, 2),
            }
        n = len(valid_win)
        reg = collections.Counter(x["regime"] for x in valid_win)
        zs = [x["z"] for x in valid_win]
        ups = [x["up"] for x in valid_win]
        stills = sum(1 for x in valid_win if x["still"])
        foots = [x["fn_l"] + x["fn_r"] for x in valid_win]
        trans = sum(1 for i in range(1, n) if valid_win[i]["regime"] != valid_win[i - 1]["regime"])
        top_reg, top_cnt = reg.most_common(1)[0]
        return {
            "span_s": int(span_s),
            "wall_s": round(now_t, 1),
            "tick": win[-1]["tick"],
            "min_z": round(min(zs), 3),
            "mean_z": round(sum(zs) / n, 3),
            "max_z": round(max(zs), 3),
            "max_up": round(max(ups), 3),
            "pct_supine": round(100.0 * reg["supine"] / n, 1),
            "pct_side": round(100.0 * reg["side"] / n, 1),
            "pct_prone": round(100.0 * reg["prone"] / n, 1),
            "pct_upright": round(100.0 * reg["upright"] / n, 1),
            "pct_still": round(100.0 * stills / n, 1),
            "dominant_regime": top_reg,
            "dominant_pct": round(100.0 * top_cnt / n, 1),
            "mean_foot_n": round(sum(foots) / n, 1),
            "transitions": trans,
            "invalid_samples": invalid_n,
            "peak_z_ever": round(self.peak_z_ever, 3),
            "peak_z_age_s": round(max(0.0, now_t - self.peak_z_time), 1),
            "max_upright_s": round(self.max_upright_s, 2),
        }

    def macro_report(self) -> dict:
        with self._lock:
            cur = dict(self.latest) if self.latest else None
            if not cur:
                return {"note": "no live stream samples yet"}
            w1 = self._window_stats_locked(60.0)
            w3 = self._window_stats_locked(180.0)
            w10 = self._window_stats_locked(600.0)
            peak_age = round(max(0.0, cur["t"] - self.peak_z_time), 1)
            absorbing = bool(
                w3
                and cur["t"] >= 90.0
                and (
                    w3.get("pct_still", 0.0) >= 65.0
                    or (w3.get("dominant_pct", 0.0) >= 90.0 and w3.get("max_z", 0.0) - w3.get("min_z", 0.0) < 0.05)
                    or peak_age >= 300.0
                )
            )
            return {
                "now": cur,
                "all_time": {
                    "peak_z_ever": round(self.peak_z_ever, 3),
                    "peak_z_age_s": peak_age,
                    "max_upright_s": round(self.max_upright_s, 2),
                    "total_regime_transitions": self.total_transitions,
                    "keyframes_buffered": len(self.keyframes),
                },
                "absorbing_state_alert": absorbing,
                "windows": {"last_1m": w1, "last_3m": w3, "last_10m": w10},
            }

    def _stamp_panel(self, img: Image.Image, label: str, smp: dict) -> Image.Image:
        panel = img.resize((320, 240))
        draw = ImageDraw.Draw(panel)
        draw.rectangle([(0, 0), (320, 28)], fill=(12, 14, 18))
        mm, ss = divmod(int(smp.get("t", 0.0)), 60)
        line1 = f"{label} t={mm:02d}:{ss:02d} [{smp.get('regime', '?')}]"
        line2 = f"z={smp.get('z', 0):.2f}m up={smp.get('up', 0):.2f} face={smp.get('face', 0):+.2f} fn={smp.get('fn_l', 0):.0f}/{smp.get('fn_r', 0):.0f}N"
        draw.text((4, 2), line1, fill=(255, 220, 90))
        draw.text((4, 14), line2, fill=(225, 235, 245))
        return panel

    def build_filmstrip(self, out_jpg: Path) -> tuple[bool, str]:
        """Stitch a 6-panel (3x2, 960x480) annotated time-lapse contact sheet."""
        live_dual = grab_retina_image(self.retina_path)
        live_smp = read_one_sample(self.obs_sock)
        with self._lock:
            kfs = list(self.keyframes)
            pk = self.peak_frame
            if live_smp is None and self.latest is not None:
                live_smp = dict(self.latest)

        if live_dual is None:
            return False, "(retina unavailable)"

        w, h = live_dual.size
        n_panels = 3 if w >= 900 else 2
        pw = w // n_panels
        now_head = live_dual.crop((0, 0, pw, h))
        now_view = live_dual.crop((pw, 0, pw * 2, h))
        now_bird = live_dual.crop((pw * 2, 0, w, h)) if n_panels >= 3 else None
        smp_now = live_smp or {"t": 0.0, "z": 0.0, "up": 0.0, "face": 0.0, "fn_l": 0.0, "fn_r": 0.0, "regime": "?"}

        # On boot (or <2 historical keyframes), save annotated boot snapshot (3-panel if bird's-eye available)
        if len(kfs) < 2:
            if now_bird is not None:
                sheet = Image.new("RGB", (960, 240), (10, 10, 12))
                sheet.paste(self._stamp_panel(now_head, "HEAD POV", smp_now), (0, 0))
                sheet.paste(self._stamp_panel(now_view, "3RD-PERSON NOW", smp_now), (320, 0))
                sheet.paste(self._stamp_panel(now_bird, "BIRD'S-EYE NOW", smp_now), (640, 0))
                sheet.save(out_jpg, quality=86)
                return True, "Attached 3-panel boot snapshot (left=head POV, mid=3rd-person, right=top-down bird's-eye)"
            sheet = Image.new("RGB", (640, 240), (10, 10, 12))
            sheet.paste(self._stamp_panel(now_head, "HEAD POV", smp_now), (0, 0))
            sheet.paste(self._stamp_panel(now_view, "3RD-PERSON NOW", smp_now), (320, 0))
            sheet.save(out_jpg, quality=86)
            return True, "Attached 2-panel boot snapshot (left=egocentric head POV, right=3rd-person overview)"

        # Pick past keyframes + PEAK + live views = 6 panels (3x2)
        idxs = [0, len(kfs) // 2] if now_bird is not None else [0, len(kfs) // 2, max(0, len(kfs) - 2)]
        panels: list[tuple[str, dict, Image.Image]] = []
        labels = ["EARLIER", "RECENT"] if now_bird is not None else ["EARLIER", "MID-WINDOW", "RECENT"]
        for lbl, idx in zip(labels, idxs):
            smp_k, raw_k = kfs[idx]
            try:
                im_k = Image.open(io.BytesIO(raw_k)).convert("RGB")
                panels.append((lbl, smp_k, im_k))
            except Exception:
                pass
        if pk is not None:
            try:
                im_p = Image.open(io.BytesIO(pk[1])).convert("RGB")
                panels.append(("PEAK HEIGHT", pk[0], im_p))
            except Exception:
                panels.append(("RECENT-2", kfs[-1][0], now_view))
        else:
            panels.append(("RECENT-2", kfs[-1][0], now_view))
        panels.append(("HEAD POV NOW", smp_now, now_head))
        panels.append(("3RD-PERSON NOW", smp_now, now_view))
        if now_bird is not None:
            panels.append(("BIRD'S-EYE NOW", smp_now, now_bird))

        sheet = Image.new("RGB", (960, 480), (10, 10, 12))
        for i, (lbl, smp_i, im_i) in enumerate(panels[:6]):
            r, c = divmod(i, 3)
            sheet.paste(self._stamp_panel(im_i, lbl, smp_i), (c * 320, r * 240))
        sheet.save(out_jpg, quality=84)
        if now_bird is not None:
            return (
                True,
                f"Attached 6-panel (3x2) time-lapse filmstrip.jpg: top=[EARLIER, RECENT, PEAK HEIGHT z={self.peak_z_ever:.2f}m], "
                f"bottom=[HEAD POV NOW, 3RD-PERSON NOW, BIRD'S-EYE NOW]",
            )
        return (
            True,
            f"Attached 6-panel (3x2) time-lapse filmstrip.jpg: top=[EARLIER, MID-WINDOW, RECENT], "
            f"bottom=[PEAK HEIGHT z={self.peak_z_ever:.2f}m, HEAD POV NOW, 3RD-PERSON NOW]",
        )


def scan_architecture(home: Path) -> dict[str, dict]:
    """Extract architectural skeleton ONLY (headers + byte sizes, never raw motor code)."""
    cmd_root = home / "cap" / "command"
    arch: dict[str, dict] = {}
    if not cmd_root.exists():
        return arch
    for d in sorted(cmd_root.iterdir()):
        run_p = d / "run"
        if not d.is_dir() or not run_p.exists():
            continue
        try:
            raw = run_p.read_text(encoding="utf-8", errors="replace")
        except Exception:
            continue
        hdrs: dict[str, str] = {}
        for line in raw.splitlines()[:45]:
            s = line.strip()
            if s.startswith("#!"):
                continue
            if not s.startswith("#"):
                if s:
                    break
                continue
            m = re.match(r"^#\s*([a-zA-Z_]+)\s*:\s*(.*)$", s)
            if m:
                k = m.group(1).lower()
                if k in HEADER_KEYS:
                    hdrs[k] = m.group(2).strip()[:120]
        arch[d.name] = {
            "bytes": len(raw.encode("utf-8")),
            "lines": raw.count("\n") + 1,
            "headers": hdrs,
        }
    return arch


def diff_architecture(prev: dict[str, dict], curr: dict[str, dict]) -> dict:
    prev_names = set(prev.keys())
    curr_names = set(curr.keys())
    added = sorted(curr_names - prev_names)
    removed = sorted(prev_names - curr_names)
    topo_keys = ("sense", "owns", "after", "fallback", "when", "async")
    topo_changed: list[str] = []
    monolith_alerts: list[str] = []
    for name in sorted(curr_names):
        c = curr[name]
        p = prev.get(name)
        if c["bytes"] > MONOLITH_BYTES and (p is None or p["bytes"] <= MONOLITH_BYTES or c["bytes"] - p["bytes"] > 2048):
            monolith_alerts.append(f"{name} ({c['bytes']} B, {c['lines']} lines)")
        if p is not None:
            ch = {k: c["headers"].get(k, "") for k in topo_keys}
            ph = {k: p["headers"].get(k, "") for k in topo_keys}
            if ch != ph:
                diffs = [f"{k}: {ph[k]!r} -> {ch[k]!r}" for k in topo_keys if ch[k] != ph[k]]
                topo_changed.append(f"{name} ({'; '.join(diffs)})")
    return {
        "structural": bool(added or removed or topo_changed or monolith_alerts),
        "added": added,
        "removed": removed,
        "topology_changed": topo_changed,
        "monolith_alerts": monolith_alerts,
    }


def open_rung_intents(home: Path) -> list[dict]:
    ev_path = home / "events.jsonl"
    if not ev_path.exists():
        return []
    opened: dict[str, dict] = {}
    with open(ev_path, "r", encoding="utf-8", errors="replace") as f:
        for line in f:
            if not line.strip():
                continue
            try:
                ev = json.loads(line)
            except Exception:
                continue
            name = ev.get("name")
            pl = ev.get("payload") or {}
            iname = str(pl.get("name") or "")
            if not iname.startswith("rung/"):
                continue
            if name == "intent.declared":
                opened[iname] = {
                    "name": iname,
                    "summary": str(pl.get("summary") or ""),
                    "description": str(pl.get("description") or ""),
                    "seq": ev.get("seq"),
                }
            elif name == "intent.closed":
                opened.pop(iname, None)
    return list(opened.values())


def recent_body_events(home: Path) -> dict:
    ev_path = home / "events.jsonl"
    sleeps: list[str] = []
    installs: list[str] = []
    surprises: list[str] = []
    facts: list[str] = []
    wakes = 0
    if ev_path.exists():
        with open(ev_path, "r", encoding="utf-8", errors="replace") as f:
            for line in f:
                if not line.strip():
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                nm = ev.get("name")
                pl = ev.get("payload") or {}
                seq = ev.get("seq")
                if nm == "embody.woke":
                    wakes += 1
                elif nm == "embody.slept":
                    sleeps.append(f"seq {seq}: {str(pl.get('note') or '')[:220]}")
                elif nm == "embody.installed":
                    installs.append(f"seq {seq}: {pl.get('names')}")
                elif nm in ("embody.surprised", "embody.held", "embody.withdrawn"):
                    surprises.append(
                        f"seq {seq} {nm}: {pl.get('reflex')} | {str(pl.get('expected') or pl.get('why') or '')[:140]}"
                    )
                elif nm == "fact.learned":
                    facts.append(f"seq {seq}: {str(pl.get('text') or '')[:200]}")
    return {
        "total_left_wakes": wakes,
        "recent_sleeps": sleeps[-5:],
        "recent_installs": installs[-6:],
        "recent_surprises": surprises[-6:],
        "recent_facts": facts[-6:],
    }


def custom_views(home: Path) -> dict[str, str]:
    brief = run_self(home, "brief")
    names: list[str] = []
    in_views = False
    for line in brief.splitlines():
        if line.startswith("## views"):
            in_views = True
            continue
        if in_views and line.startswith("## "):
            break
        if in_views and line.startswith("- "):
            nm = line[2:].split("—", 1)[0].split(" ", 1)[0].strip()
            if nm and nm not in PROTECTED_VIEWS:
                names.append(nm)
    out: dict[str, str] = {}
    for nm in names[:6]:
        body = run_self(home, "view", nm, "--brief").strip()
        if not body:
            body = run_self(home, "view", nm).strip()
        if body:
            out[nm] = body[:1400]
    return out


def install_right_view(home: Path, mv: dict) -> str:
    """Validate and install a read-only diagnostic `self view` authored by Right."""
    raw_name = str(mv.get("name") or "").strip().lower()
    name = re.sub(r"[^a-z0-9_-]+", "-", raw_name).strip("-")[:32]
    summary = str(mv.get("summary") or "").strip()[:100]
    script = str(mv.get("script") or "").strip()
    if not name or not script or name in PROTECTED_VIEWS:
        return ""
    if not script.startswith("#!"):
        script = "#!/usr/bin/env python3\n" + script
    script = script + "\n"

    # Dry-run test on live events.jsonl before committing to self
    ev_path = home / "events.jsonl"
    try:
        ev_text = ev_path.read_text(encoding="utf-8", errors="replace") if ev_path.exists() else ""
        test_path = Path(f"/tmp/right_view_test_{os.getpid()}.py")
        test_path.write_text(script, encoding="utf-8")
        os.chmod(test_path, 0o700)
        try:
            r = subprocess.run([str(test_path)], input=ev_text, text=True, capture_output=True, timeout=4.0)
        finally:
            test_path.unlink(missing_ok=True)
        if r.returncode != 0 or not r.stdout.strip():
            log(f"make_view '{name}' rejected in dry-run (rc={r.returncode}, stderr={r.stderr.strip()[:120]})")
            return ""
    except Exception as exc:
        log(f"make_view '{name}' dry-run error: {exc}")
        return ""

    env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="right")
    r = subprocess.run(
        ["self", "make", "view", name, summary or f"Right Hemisphere diagnostic view ({name})"],
        input=script,
        text=True,
        capture_output=True,
        timeout=10.0,
        env=env,
    )
    if r.returncode == 0:
        log(f"installed Right diagnostic view/{name}")
        return name
    log(f"self make view '{name}' failed: {r.stderr.strip()[:120]}")
    return ""


def parse_json_obj(text: str) -> dict | None:
    s = text.strip()
    if not s:
        return None
    m = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", s, re.DOTALL)
    if m:
        s = m.group(1)
    try:
        obj = json.loads(s)
        if isinstance(obj, dict):
            return obj
    except Exception:
        pass
    # Recover cleanly when a local model omits 1-2 trailing closing braces on a valid JSON object
    if s.startswith("{"):
        depth = 0
        in_str = False
        esc = False
        for ch in s:
            if esc:
                esc = False
                continue
            if ch == "\\":
                esc = True
                continue
            if ch == '"':
                in_str = not in_str
                continue
            if not in_str:
                if ch == "{":
                    depth += 1
                elif ch == "}":
                    depth -= 1
        if 0 < depth <= 3 and not in_str:
            try:
                obj = json.loads(s + ("}" * depth))
                if isinstance(obj, dict):
                    return obj
            except Exception:
                pass
    starts = [i for i, ch in enumerate(s) if ch == "{"]
    for st in reversed(starts):
        for en in range(len(s), st, -1):
            if s[en - 1] != "}":
                continue
            try:
                obj = json.loads(s[st:en])
                if isinstance(obj, dict) and ("action" in obj or "audit" in obj or "declare_rung" in obj):
                    return obj
            except Exception:
                continue
    return None


def _needs_gpu_lock(harness: str, model: str) -> bool:
    if harness == "claude":
        return False
    m = (model or "").lower()
    return m.startswith("polystrata/") or m.startswith("llamacpp/") or m.startswith("local/")


def _with_gpu_lock(log_dir: Path, fn, enabled: bool = True):
    if not enabled:
        return fn()
    lock_p = log_dir.parent.parent / ".llm_lock"
    with open(lock_p, "a+") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            return fn()
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


def call_right_llm(prompt: str, img_path: Path | None, harness: str, model: str, cwd: Path, log_dir: Path, stub: str = "") -> dict | None:
    return _with_gpu_lock(log_dir, lambda: _call_right_llm_unlocked(prompt, img_path, harness, model, cwd, log_dir, stub=stub), enabled=_needs_gpu_lock(harness, model))


def _call_right_llm_unlocked(prompt: str, img_path: Path | None, harness: str, model: str, cwd: Path, log_dir: Path, stub: str = "") -> dict | None:
    stub = stub or os.environ.get("ROBO_RIGHT_CMD", "")
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    (log_dir / f"{stamp}.right.prompt").write_text(prompt, encoding="utf-8")

    try:
        if stub:
            r = subprocess.run(["/bin/sh", "-c", stub], input=prompt, text=True, capture_output=True, cwd=str(cwd), timeout=120)
            (log_dir / f"{stamp}.right.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            return parse_json_obj(r.stdout)

        if harness == "opencode":
            cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", model]
            if img_path and img_path.exists():
                cmd.extend(["-f", str(img_path)])
            cmd.append(prompt)
            r = subprocess.run(cmd, text=True, capture_output=True, cwd=str(cwd), timeout=600)
            (log_dir / f"{stamp}.right.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            texts: list[str] = []
            for line in r.stdout.splitlines():
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if ev.get("type") == "text":
                    t = ((ev.get("part") or {}).get("text") or "").strip()
                    if t:
                        texts.append(t)
            return parse_json_obj("\n".join(texts) if texts else r.stdout)

        if harness == "claude":
            cmd = ["claude", "-p", *_split_claude_model(model), "--output-format", "json", "--dangerously-skip-permissions", "--tools", "Read"]
            r = subprocess.run(cmd, input=prompt, text=True, capture_output=True, cwd=str(cwd), env=_claude_env(), timeout=600)
            (log_dir / f"{stamp}.right.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            try:
                outer = json.loads(r.stdout)
                return parse_json_obj(str(outer.get("result") or ""))
            except Exception:
                return parse_json_obj(r.stdout)

        if harness == "agy":
            cmd = ["agy", "--model", model, "--output-format", "json", "--disable-slash-commands", "--dangerously-skip-permissions", "-p", prompt]
            r = subprocess.run(cmd, text=True, capture_output=True, cwd=str(cwd), timeout=600)
            (log_dir / f"{stamp}.right.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            try:
                outer = json.loads(r.stdout)
                return parse_json_obj(str(outer.get("response") or ""))
            except Exception:
                return parse_json_obj(r.stdout)
    except subprocess.TimeoutExpired as exc:
        (log_dir / f"{stamp}.right.out").write_text(f"TIMEOUT after {exc.timeout}s\n", encoding="utf-8")
        print(f"[right] LLM call timed out after {exc.timeout}s ({harness}/{model})", flush=True)
        return None

    raise ValueError(f"unsupported harness: {harness}")


def call_text_llm(prompt: str, harness: str, model: str, cwd: Path, log_dir: Path, tag: str, stub: str = "") -> str:
    return _with_gpu_lock(log_dir, lambda: _call_text_llm_unlocked(prompt, harness, model, cwd, log_dir, tag, stub=stub), enabled=_needs_gpu_lock(harness, model))


def _split_claude_model(model: str) -> list[str]:
    if "#" in model:
        base, effort = model.split("#", 1)
        return ["--model", base, "--effort", effort]
    return ["--model", model]


def _claude_env() -> dict[str, str]:
    env = dict(os.environ)
    env.pop("CLAUDE_CODE_USE_BEDROCK", None)
    return env


def _call_text_llm_unlocked(prompt: str, harness: str, model: str, cwd: Path, log_dir: Path, tag: str, stub: str = "") -> str:
    """Single-turn text-only LLM call (used by stateless fresh-eyes Athena critic)."""
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    (log_dir / f"{stamp}.{tag}.prompt").write_text(prompt, encoding="utf-8")
    try:
        if stub:
            r = subprocess.run(["/bin/sh", "-c", stub], input=prompt, text=True, capture_output=True, cwd=str(cwd), timeout=120)
            (log_dir / f"{stamp}.{tag}.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            return r.stdout.strip()
        if harness == "opencode":
            cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", model, prompt]
            r = subprocess.run(cmd, text=True, capture_output=True, cwd=str(cwd), timeout=600)
            (log_dir / f"{stamp}.{tag}.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            texts: list[str] = []
            for line in r.stdout.splitlines():
                line = line.strip()
                if not line.startswith("{"):
                    continue
                try:
                    ev = json.loads(line)
                except Exception:
                    continue
                if ev.get("type") == "text":
                    t = ((ev.get("part") or {}).get("text") or "").strip()
                    if t:
                        texts.append(t)
            return "\n".join(texts).strip()
        if harness == "claude":
            cmd = ["claude", "-p", *_split_claude_model(model), "--output-format", "json", "--dangerously-skip-permissions", "--tools", ""]
            r = subprocess.run(cmd, input=prompt, text=True, capture_output=True, cwd=str(cwd), env=_claude_env(), timeout=600)
            (log_dir / f"{stamp}.{tag}.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            try:
                return str(json.loads(r.stdout).get("result") or "").strip()
            except Exception:
                return r.stdout.strip()
        if harness == "agy":
            cmd = ["agy", "--model", model, "--output-format", "json", "--disable-slash-commands", "--dangerously-skip-permissions", "-p", prompt]
            r = subprocess.run(cmd, text=True, capture_output=True, cwd=str(cwd), timeout=600)
            (log_dir / f"{stamp}.{tag}.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
            try:
                return str(json.loads(r.stdout).get("response") or "").strip()
            except Exception:
                return r.stdout.strip()
    except subprocess.TimeoutExpired as exc:
        (log_dir / f"{stamp}.{tag}.out").write_text(f"TIMEOUT after {exc.timeout}s\n", encoding="utf-8")
        print(f"[right] {tag} LLM call timed out after {exc.timeout}s ({harness}/{model})", flush=True)
        return ""
    raise ValueError(f"unsupported harness: {harness}")


def parse_ledger_stats(home: Path) -> list[dict]:
    """Parse `self view ledger` rows into structured precision/chosen records."""
    raw = run_self(home, "view", "ledger").strip()
    rows: list[dict] = []
    for line in raw.splitlines():
        parts = line.split("\t")
        if len(parts) < 8:
            continue
        try:
            rows.append({
                "name": parts[0].strip(),
                "kept": int(parts[1]),
                "missed": int(parts[2]),
                "unbet": int(parts[3]),
                "prec": float(parts[4]),
                "chosen": int(parts[6]),
            })
        except ValueError:
            continue
    return rows


def detect_auto_critic_target(
    home: Path,
    arch: dict[str, dict],
    macro: dict,
    edit_counts: dict[str, int],
    esc_counts: dict[str, int],
    last_critic_ts: dict[str, float],
    now_t: float,
) -> tuple[list[str], str, str]:
    """Domain-free meta-cognition triggers: (1) Churn Without Progress, (2) Green-Bet/Red-Macro Paradox."""
    all_time = macro.get("all_time") or {}
    peak_age = float(all_time.get("peak_z_age_s") or 0.0)
    absorbing = bool(macro.get("absorbing_state_alert"))
    w3 = (macro.get("windows") or {}).get("last_3m") or {}
    non_sense = {
        nm for nm, info in arch.items()
        if not info.get("headers", {}).get("sense")
    }

    def eligible(nm: str) -> bool:
        return nm in arch and (now_t - last_critic_ts.get(nm, -1e9)) >= CRITIC_COOLDOWN_S

    # Trigger 1: Churn Without Progress (authorship blindness)
    if peak_age >= 120.0 or absorbing:
        churned = [
            (edit_counts.get(nm, 0) + 2 * esc_counts.get(nm, 0), nm)
            for nm in sorted(non_sense)
            if eligible(nm) and (edit_counts.get(nm, 0) >= 3 or esc_counts.get(nm, 0) >= 2)
        ]
        if churned:
            churned.sort(reverse=True)
            targets = [nm for _, nm in churned[:2]]
            symptom = (
                f"Churn without macro progress: {', '.join(targets)} edited/escalated repeatedly "
                f"(edits={[edit_counts.get(x,0) for x in targets]}, escalations={[esc_counts.get(x,0) for x in targets]}) "
                f"while peak_z={all_time.get('peak_z_ever')}m has been stagnant for {peak_age:.0f}s "
                f"(last 3m: regime={w3.get('dominant_regime')} {w3.get('dominant_pct')}%, still={w3.get('pct_still')}%, max_z={w3.get('max_z')}m)."
            )
            return targets, "churn_without_progress", symptom

    # Trigger 2: Green-Bet / Red-Macro Paradox (silent contract/physics bug)
    if absorbing or peak_age >= 180.0:
        ledger = parse_ledger_stats(home)
        green = [
            (r["chosen"], r["name"], r["prec"], r["kept"], r["missed"])
            for r in ledger
            if r["name"] in non_sense and eligible(r["name"]) and r["prec"] >= 0.85 and r["chosen"] >= 50
        ]
        if green:
            green.sort(reverse=True)
            targets = [x[1] for x in green[:2]]
            summary = ", ".join(f"{x[1]}(prec={x[2]:.2f}, kept={x[3]}/{x[3]+x[4]}, chosen={x[0]})" for x in green[:2])
            symptom = (
                f"Green-bet / red-macro paradox: dominant reflex(es) {summary} pass their own bets cleanly, "
                f"yet macro timeline shows stagnation (peak_z={all_time.get('peak_z_ever')}m unchanged for {peak_age:.0f}s, "
                f"last 3m: regime={w3.get('dominant_regime')} {w3.get('dominant_pct')}%, still={w3.get('pct_still')}%, max_z={w3.get('max_z')}m)."
            )
            return targets, "green_bet_red_macro", symptom

    return [], "", ""


def run_athena_critic(
    home: Path,
    files: list[str],
    trigger_kind: str,
    symptom: str,
    harness: str,
    model: str,
    right_cwd: Path,
    log_dir: Path,
    last_critic_ts: dict[str, float],
    critic_cmd: str = "",
) -> bool:
    """Invoke stateless fresh-eyes Athena critic on 1-2 reflex files and record `critic.diagnosis`."""
    now_t = time.monotonic()
    clean_files: list[str] = []
    blocks: list[str] = []
    total_bytes = 0
    for raw_nm in files[:2]:
        nm = Path(str(raw_nm).strip()).name
        if not nm or nm in clean_files:
            continue
        if (now_t - last_critic_ts.get(nm, -1e9)) < CRITIC_COOLDOWN_S:
            continue
        p = home / "cap" / "command" / nm / "run"
        if not p.exists():
            continue
        src = p.read_text(encoding="utf-8", errors="replace")
        if len(src) > CRITIC_MAX_FILE_BYTES:
            src = src[:CRITIC_MAX_FILE_BYTES] + "\n# ... [truncated]\n"
        if total_bytes + len(src) > 8500 and blocks:
            break
        total_bytes += len(src)
        clean_files.append(nm)
        blocks.append(f"### {nm}\n```python\n{src.strip()}\n```")

    if not clean_files:
        return False

    prompt = CRITIC_PROMPT_TEMPLATE.format(
        contract=CRITIC_HARDWARE_CONTRACT,
        symptom=symptom.strip()[:500],
        file_list=", ".join(clean_files),
        code_block="\n\n".join(blocks),
    )
    log(f"summoning ATHENA critic ({trigger_kind}) on {clean_files}")
    diag = call_text_llm(prompt, harness, model, right_cwd, log_dir, tag="critic", stub=critic_cmd)
    if not diag:
        log("WARNING: Athena critic returned empty diagnosis")
        return False
    diag = diag[:1800]
    for nm in clean_files:
        last_critic_ts[nm] = now_t
    ev = json.dumps({
        "name": "critic.diagnosis",
        "payload": {
            "trigger": trigger_kind,
            "files": clean_files,
            "symptom": symptom.strip()[:300],
            "diagnosis": diag,
        },
    }) + "\n"
    run_self(home, "hear", stdin_text=ev, caller="critic")
    log(f"ATHENA committed critic.diagnosis on {clean_files} ({len(diag)} chars)")
    return True


def slugify_rung(raw: str) -> str:
    s = raw.strip().lower()
    if s.startswith("intent/"):
        s = s[len("intent/"):]
    if s.startswith("rung/"):
        s = s[len("rung/"):]
    s = re.sub(r"[^a-z0-9_-]+", "-", s).strip("-")
    return f"rung/{s[:48]}" if s else ""


def wait_for_left_idle(lock_path: Path, max_wait_s: float = 120.0) -> None:
    t0 = time.monotonic()
    while lock_path.exists() and (time.monotonic() - t0) < max_wait_s:
        try:
            if time.time() - lock_path.stat().st_mtime > 1800:
                break
        except FileNotFoundError:
            break
        time.sleep(0.5)


def run_right_audit(
    agent_dir: Path,
    home: Path,
    observer: MacroObserver,
    trigger_reason: str,
    prev_arch: dict[str, dict],
    harness: str,
    model: str,
    right_cwd: Path,
    log_dir: Path,
    nudge_left: bool,
    right_cmd: str = "",
    critic_cmd: str = "",
    steer_text: str = "",
    edit_counts: dict[str, int] | None = None,
    esc_counts: dict[str, int] | None = None,
    last_critic_ts: dict[str, float] | None = None,
) -> tuple[dict[str, dict], bool]:
    curr_arch = scan_architecture(home)
    adiff = diff_architecture(prev_arch, curr_arch)
    filmstrip_jpg = right_cwd / "filmstrip.jpg"
    has_img, img_caption = observer.build_filmstrip(filmstrip_jpg)
    macro = observer.macro_report()
    if "note" in macro:
        smp = read_one_sample()
        if smp:
            macro = {"now": smp, "note": "boot snapshot before macro windows accumulated"}

    graph = run_self(home, "view", "graph").strip()[:2500]
    ledger = run_self(home, "view", "ledger").strip()[:2000]
    right_hist = run_self(home, "view", "right").strip()[:2500]
    rungs = open_rung_intents(home)
    recent = recent_body_events(home)
    views = custom_views(home)

    arch_lines = []
    for name, info in sorted(curr_arch.items()):
        hdr = ", ".join(f"#{k}:{v}" for k, v in info["headers"].items())
        arch_lines.append(f"- {name} ({info['bytes']} B, {info['lines']} lines): {hdr or '(no headers)'}")
    arch_block = "\n".join(arch_lines) if arch_lines else "(no commands installed yet)"

    views_block = ""
    if views:
        parts = [f"### self view {k}\n{v}" for k, v in views.items()]
        views_block = "\n\n## Diagnostic Views (Authored by Right or Left)\n" + "\n\n".join(parts)

    steer_block = f"\n\n## Lineage Metis & Bottom-Up Steering\n{steer_text.strip()}\n" if steer_text.strip() else ""

    footer = (
        f"\nFirst call the `Read` tool once on `{filmstrip_jpg}` to visually inspect the filmstrip, then reply immediately with the single JSON object. Do NOT run shell commands or edit any files.\n"
        if (harness == "claude" and has_img)
        else "\nDo NOT run shell commands or edit any files — everything you need (including the attached filmstrip.jpg) is already provided above. Reply immediately with the single JSON object.\n"
    )
    prompt = (
        RIGHT_HEMISPHERE_PROMPT.strip()
        + steer_block
        + f"\n\n---\n## Why You Were Woken\n{trigger_reason}\n"
        + f"\n## Visual Time-Lapse Filmstrip\n{img_caption} (path: `{filmstrip_jpg}`)\n"
        + f"\n## Right's Independent Macro Timeline & Stagnation Sensor\n```json\n{json.dumps(macro, indent=2)}\n```\n"
        + f"\n## Currently Active Rung (`intent/rung/*`)\n```json\n{json.dumps(rungs, indent=2)}\n```\n"
        + f"\n## Structural Diff Since Your Last Audit\n```json\n{json.dumps(adiff, indent=2)}\n```\n"
        + f"\n## Architectural Skeleton (Slots & Sizes Only — No Motor Code)\n{arch_block}\n"
        + f"\n## Reflex Graph (`self view graph`)\n{graph or '(empty)'}\n"
        + f"\n## Bet Ledger (`self view ledger`)\n{ledger or '(empty)'}\n"
        + f"\n## Recent Body Events\n```json\n{json.dumps(recent, indent=2)}\n```\n"
        + views_block
        + f"\n\n## Your Prior Audits (`self view right`)\n{right_hist or '(first audit)'}\n"
        + footer
    )

    log(f"waking ({trigger_reason[:110]}) | cmds={len(curr_arch)} open_rungs={[r['name'] for r in rungs]}")
    dec = call_right_llm(prompt, filmstrip_jpg if has_img else None, harness, model, right_cwd, log_dir, stub=right_cmd)
    if not dec:
        log("WARNING: failed to parse JSON decision from Right LLM")
        return curr_arch, False

    action = str(dec.get("action") or "hold").strip().lower()
    if action not in ("declare", "climb", "step_down", "refactor", "hold"):
        action = "hold"
    audit = str(dec.get("audit") or "").strip()[:600]
    close_obj = dec.get("close_rung") if isinstance(dec.get("close_rung"), dict) else {}
    decl_obj = dec.get("declare_rung") if isinstance(dec.get("declare_rung"), dict) else {}
    mv_obj = dec.get("make_view") if isinstance(dec.get("make_view"), dict) else {}
    sc_obj = dec.get("summon_critic") if isinstance(dec.get("summon_critic"), dict) else {}
    wake_left = str(dec.get("wake_left") or "").strip()[:280]

    installed_view = ""
    if mv_obj.get("name") and mv_obj.get("script"):
        installed_view = install_right_view(home, mv_obj)

    # Summon stateless fresh-eyes Athena critic (explicit Hermes summon OR domain-free auto triggers)
    critic_ran = False
    if last_critic_ts is not None:
        sc_files = [str(x) for x in (sc_obj.get("files") or []) if str(x).strip()]
        sc_symptom = str(sc_obj.get("symptom") or "").strip()
        if sc_files and sc_symptom:
            critic_ran = run_athena_critic(
                home, sc_files, "hermes_summon", sc_symptom, harness, model, right_cwd, log_dir, last_critic_ts, critic_cmd=critic_cmd
            )
        elif edit_counts is not None and esc_counts is not None:
            auto_files, auto_kind, auto_sym = detect_auto_critic_target(
                home, curr_arch, macro, edit_counts, esc_counts, last_critic_ts, time.monotonic()
            )
            if auto_files:
                critic_ran = run_athena_critic(
                    home, auto_files, auto_kind, auto_sym, harness, model, right_cwd, log_dir, last_critic_ts, critic_cmd=critic_cmd
                )
        if critic_ran and not wake_left:
            wake_left = "Fresh-eyes Athena critic posted a surgical code diagnosis in `self view critic`; fix the cited bugs now."

    close_name = slugify_rung(str(close_obj.get("name") or ""))
    close_outcome = str(close_obj.get("outcome") or "completed").strip().lower()
    if close_outcome not in ("completed", "superseded"):
        close_outcome = "completed"
    close_reason = str(close_obj.get("reason") or audit or "updated by right hemisphere").strip()[:280]

    decl_name = slugify_rung(str(decl_obj.get("name") or ""))
    decl_summary = str(decl_obj.get("summary") or "").strip()[:120]
    decl_desc = str(decl_obj.get("description") or "").strip()[:1200]

    events: list[str] = []
    open_names = {r["name"] for r in rungs}

    closed_any = False
    if close_name and close_name in open_names:
        events.append(json.dumps({
            "name": "intent.closed",
            "payload": {"name": close_name, "outcome": close_outcome, "reason": close_reason},
        }))
        open_names.discard(close_name)
        closed_any = True

    if decl_name and decl_summary and decl_name not in open_names:
        for stale in sorted(open_names):
            events.append(json.dumps({
                "name": "intent.closed",
                "payload": {"name": stale, "outcome": "superseded", "reason": f"superseded by {decl_name}: {audit[:160]}"},
            }))
            closed_any = True
        events.append(json.dumps({
            "name": "intent.declared",
            "payload": {
                "name": decl_name,
                "summary": decl_summary,
                "description": decl_desc or decl_summary,
            },
        }))
    elif not open_names and not decl_name and action != "hold":
        fallback_name = "rung/first-controlled-primitive"
        events.append(json.dumps({
            "name": "intent.declared",
            "payload": {
                "name": fallback_name,
                "summary": "Establish first repeatable controlled posture primitive from the floor",
                "description": audit or "Build a clean modular reflex stack (# sense:, # owns: tune, # after: tune, # fallback:) with a falsifiable physical bet.",
            },
        }))
        decl_name = fallback_name

    events.append(json.dumps({
        "name": "right.audit",
        "payload": {
            "trigger": trigger_reason[:160],
            "action": action,
            "audit": audit,
            "closed": close_name if closed_any else "",
            "declared": decl_name if (decl_name and decl_summary) else "",
            "made_view": installed_view,
            "wake_left": wake_left,
            "cmds": sorted(curr_arch.keys()),
        },
    }))

    run_self(home, "hear", stdin_text="\n".join(events) + "\n", caller="right")
    log(
        f"committed action={action} closed={close_name if closed_any else '-'} "
        f"declared={decl_name or '-'} view={installed_view or '-'} wake_left={bool(wake_left)}"
    )

    if nudge_left and wake_left and (action != "hold" or critic_ran):
        lock_path = agent_dir / ".left_awake"
        if not lock_path.exists():
            for attempt in range(2):
                try:
                    subprocess.run(
                        ["embody", "mind", str(agent_dir), f"RIGHT HEMISPHERE ({action}): {wake_left}"],
                        capture_output=True,
                        text=True,
                        timeout=20,
                        check=True,
                    )
                    log(f"nudged Left via embody mind: {wake_left[:100]}")
                    break
                except Exception as exc:
                    log(f"embody mind nudge attempt {attempt+1} failed: {exc}")
                    time.sleep(3.0)

    return curr_arch, closed_any


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--agent-dir", required=True)
    ap.add_argument("--harness", default="opencode")
    ap.add_argument("--model", default="amazon-bedrock/global.openai.gpt-6.3-astra#low")
    ap.add_argument("--plateau-wakes", type=int, default=3)
    ap.add_argument("--right-cmd", default="")
    ap.add_argument("--critic-cmd", default="")
    ap.add_argument("--steer-file", default="")
    ap.add_argument("--boot-only", action="store_true")
    args = ap.parse_args()

    agent_dir = Path(args.agent_dir).resolve()
    home = agent_dir / "home"
    lock_path = agent_dir / ".left_awake"
    log_dir = agent_dir / "runs" / "right"
    right_cwd = Path("/tmp/right_hemisphere_cwd")
    log_dir.mkdir(parents=True, exist_ok=True)
    right_cwd.mkdir(parents=True, exist_ok=True)
    steer_text = ""
    if args.steer_file and Path(args.steer_file).exists():
        steer_text = Path(args.steer_file).read_text(encoding="utf-8", errors="replace").strip()[:4500]

    observer = MacroObserver(home)
    if not args.boot_only:
        observer.start()

    prev_arch = scan_architecture(home)
    for _boot_try in range(3):
        if open_rung_intents(home):
            break
        prev_arch, _ = run_right_audit(
            agent_dir=agent_dir,
            home=home,
            observer=observer,
            trigger_reason="Initial boot: robot is lying flat on the kitchen floor with all 43 motors OFF. Choose Rung 1 (and optionally author your first diagnostic view).",
            prev_arch=prev_arch,
            harness=args.harness,
            model=args.model,
            right_cwd=right_cwd,
            log_dir=log_dir,
            nudge_left=False,
            right_cmd=args.right_cmd,
            steer_text=steer_text,
        )
        if not open_rung_intents(home):
            time.sleep(2.0)
    if args.boot_only:
        return 0

    cursor = last_event_id(home)
    left_wakes_since_audit = 0
    still_windows_in_a_row = 0
    pending_reasons: list[str] = []
    last_sleep_note = ""
    edit_counts: dict[str, int] = collections.Counter()
    esc_counts: dict[str, int] = collections.Counter()
    last_critic_ts: dict[str, float] = {}
    last_peak_z_seen: float = 0.0
    log(f"watching home={home} via self watch --after {cursor} --follow (plateau={args.plateau_wakes})")

    try:
        while True:
            env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="right")
            proc = subprocess.Popen(
                ["self", "watch", "--after", cursor, "--timeout", "10m", "--follow"],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                env=env,
            )
            ended = False
            try:
                assert proc.stdout is not None
                for line in proc.stdout:
                    line = line.strip()
                    if not line:
                        continue
                    try:
                        ev = json.loads(line)
                    except Exception:
                        continue
                    ev_id = str(ev.get("id") or "")
                    if ev_id:
                        cursor = ev_id
                    nm = str(ev.get("name") or "")
                    by = str(ev.get("by") or "")
                    pl = ev.get("payload") or {}

                    if nm == "embody.ended":
                        log("received embody.ended — shutting down cleanly")
                        ended = True
                        break
                    if nm == "right.audit":
                        continue

                    if nm == "macro.window":
                        # Reset churn/escalation counters whenever the body sets a genuine new height PR
                        cur_peak = float(pl.get("peak_z_ever") or 0.0)
                        if cur_peak >= last_peak_z_seen + 0.05:
                            last_peak_z_seen = cur_peak
                            edit_counts.clear()
                            esc_counts.clear()
                        # Independent physical absorbing-state detector (fires even while Left sleeps!)
                        pct_still = float(pl.get("pct_still") or 0.0)
                        dom_pct = float(pl.get("dominant_pct") or 0.0)
                        z_span = float(pl.get("max_z") or 0.0) - float(pl.get("min_z") or 0.0)
                        if pct_still >= 75.0 or (dom_pct >= 95.0 and z_span < 0.04 and float(pl.get("max_z") or 0.0) < 0.45):
                            still_windows_in_a_row += 1
                        else:
                            still_windows_in_a_row = 0
                        if still_windows_in_a_row >= 2 and not lock_path.exists():
                            still_windows_in_a_row = 0
                            trig = (
                                f"absorbing-state macro alert: 2 consecutive minutes stalled "
                                f"(regime={pl.get('dominant_regime')} {dom_pct:.0f}%, still={pct_still:.0f}%, "
                                f"max_z={pl.get('max_z')}m, peak_z_age={pl.get('peak_z_age_s')}s)"
                            )
                            prev_arch, _ = run_right_audit(
                                agent_dir=agent_dir,
                                home=home,
                                observer=observer,
                                trigger_reason=trig,
                                prev_arch=prev_arch,
                                harness=args.harness,
                                model=args.model,
                                right_cwd=right_cwd,
                                log_dir=log_dir,
                                nudge_left=True,
                                right_cmd=args.right_cmd,
                                critic_cmd=args.critic_cmd,
                                steer_text=steer_text,
                                edit_counts=edit_counts,
                                esc_counts=esc_counts,
                                last_critic_ts=last_critic_ts,
                            )
                            left_wakes_since_audit = 0
                            cursor = last_event_id(home)
                        continue

                    if by in ("right", "critic"):
                        continue

                    if nm == "script.installed" and pl.get("type") == "command":
                        cname = str(pl.get("name") or "")
                        if cname:
                            edit_counts[cname] += 1
                    elif nm in ("embody.withdrawn", "embody.held"):
                        rname = str(pl.get("reflex") or "")
                        if rname:
                            esc_counts[rname] += 1
                        if nm == "embody.held" and pl.get("impasse") == "failed":
                            pending_reasons.append(f"reflex crash held: {rname} ({str(pl.get('why') or '')[:100]})")
                    elif nm == "command.declared":
                        cname = str(pl.get("name") or "")
                        if cname and cname not in prev_arch:
                            pending_reasons.append(f"Left constructed command/{cname}")
                    elif nm == "capability.retired":
                        pending_reasons.append(f"Left retired {pl.get('type')}/{pl.get('name')}")
                    elif nm == "intent.closed" and str(pl.get("name") or "").startswith("rung/"):
                        pending_reasons.append(f"intent/{pl.get('name')} closed by {by}")
                    elif nm == "embody.slept":
                        last_sleep_note = str(pl.get("note") or "")
                        if HANDOFF_RE.search(last_sleep_note):
                            pending_reasons.append(f"Left sleep handoff: {last_sleep_note[:140]}")
                    elif nm == "left.wake_done":
                        time.sleep(1.5)
                        wait_for_left_idle(lock_path, max_wait_s=60.0)
                        left_wakes_since_audit += 1

                        curr_arch = scan_architecture(home)
                        adiff = diff_architecture(prev_arch, curr_arch)
                        reasons = list(pending_reasons)
                        pending_reasons.clear()

                        if adiff["added"]:
                            reasons.append(f"constructed commands {adiff['added']}")
                        if adiff["removed"]:
                            reasons.append(f"deconstructed/removed commands {adiff['removed']}")
                        if adiff["topology_changed"]:
                            reasons.append(f"slot/header topology changed: {adiff['topology_changed']}")
                        if adiff["monolith_alerts"]:
                            reasons.append(f"monolith bloat alert: {adiff['monolith_alerts']}")
                        if not open_rung_intents(home):
                            reasons.append("no active intent/rung/* open")
                        if left_wakes_since_audit >= args.plateau_wakes and not reasons:
                            reasons.append(
                                f"plateau guard: {left_wakes_since_audit} consecutive Left wakes without audit/rung closure"
                            )

                        if reasons:
                            trigger_str = "; ".join(dict.fromkeys(reasons))
                            if last_sleep_note:
                                trigger_str += f" | last sleep note: {last_sleep_note[:160]}"
                            prev_arch, _ = run_right_audit(
                                agent_dir=agent_dir,
                                home=home,
                                observer=observer,
                                trigger_reason=trigger_str,
                                prev_arch=prev_arch,
                                harness=args.harness,
                                model=args.model,
                                right_cwd=right_cwd,
                                log_dir=log_dir,
                                nudge_left=True,
                                right_cmd=args.right_cmd,
                                critic_cmd=args.critic_cmd,
                                steer_text=steer_text,
                                edit_counts=edit_counts,
                                esc_counts=esc_counts,
                                last_critic_ts=last_critic_ts,
                            )
                            left_wakes_since_audit = 0
                            still_windows_in_a_row = 0
                            last_sleep_note = ""
                            cursor = last_event_id(home)
                        else:
                            log(f"silent hold after Left wake #{left_wakes_since_audit}/{args.plateau_wakes} (stack intact)")
            finally:
                if proc.poll() is None:
                    proc.terminate()
                    try:
                        proc.wait(timeout=3)
                    except Exception:
                        proc.kill()
            if ended:
                break
            cursor = last_event_id(home)
    finally:
        observer.stop()
    return 0


if __name__ == "__main__":
    sys.exit(main())
