#!/usr/bin/env python3
"""Universal Domain-Free Pantheon Daemon (Hermes Right Hemisphere + Athena Fresh-Eyes Critic).

Works identically across ANY `embody` benchmark — visual (single- or dual-panel RETA v1 SHM)
or non-visual (`observe.sock` or `embody state --raw` fallback):
- Left (Hephaestus): 50–500 Hz code & mechanics workbench (`./mind`).
- Right (Hermes): Time-lapse visual filmstrips (when visual), independent 1m/3m/10m
  `macro.window` progress/regime/stillness timelines, architectural skeleton (code-blind),
  and read-only `make_view` diagnostic instruments.
- Critic (Athena): Stateless fresh-eyes code critic waking on (1) Churn Without Progress,
  (2) Green-Bet / Red-Macro Paradox, or (3) Explicit Hermes Summon, auditing 1–2 stuck
  reflex files against `hardware_contract.md` with zero authorship bias.
- Single-GPU friendly: uses `fcntl.flock` on `<agent_dir>/.llm_lock` so local Qwen4
  never suffers concurrent KV-cache contention across Hephaestus, Hermes, and Athena.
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

try:
    from PIL import Image, ImageDraw
except Exception:
    Image = None  # type: ignore
    ImageDraw = None  # type: ignore

HDR_FMT = "<IIQIIIIQ24s"
HDR_SIZE = struct.calcsize(HDR_FMT)
BUSY_BIT = 1 << 63

RIGHT_HEMISPHERE_PROMPT = """You are HERMES — the RIGHT HEMISPHERE (Macro Gestalt Strategist, Time Observer, and Jacob's Ladder Climber) of an embodied agent running on `embody` + `self`.

You and the LEFT HEMISPHERE (Hephaestus — Reflex Writer) intentionally inhabit **DIFFERENT WORLDS** so you generate genuinely different ideas:
- **Left's world** is high-frequency mechanics, telemetry, and code (`body/commands/`). Left is narrow-beam and easily trapped inside its own variables and incremental tweaks.
- **YOUR world** is **TIME, GESTALT, REGIMES, AND DIAGNOSTICS**. You see a **time-lapse visual filmstrip** (when the world has a camera), an independent **1m / 3m / 10m macro timeline** (`macro.window`) tracking primary progress records (`pr_ever`, `pr_age_s`), regime residency, and stillness/stagnation alerts — plus the architectural skeleton of Left's reflexes (never raw code).

You NEVER edit body code, never run `embody apply`, and never micromanage low-level parameters. You have THREE levers through `self`:
1. **Frame the ladder (`intent/rung/<slug>`):** Own ONE active rung at a time — choosing when to declare, climb, step down, refactor, or break frame completely.
2. **Build your OWN read-only diagnostic instruments (`make_view`):** Author pure read-only `self view` scripts (reading `events.jsonl` JSONL from stdin — `e.get("name") == "macro.window"` and `e.get("payload")`, plus `embody.*` / `right.audit`) to measure stagnation, absorbing states, or progress across wakes (e.g. `view/stuck`, `view/progress`). Any view you create is automatically run and shown to you on every future audit AND visible to Left.
3. **Summon the Fresh-Eyes Code Critic (`summon_critic`):** You stay code-blind by design. Whenever a specific reflex is failing, churning, or passing local bets while macro progress stalls, name 1–2 reflex files from the graph/ledger + the macro symptom in `summon_critic`. Stateless **Athena** will audit ONLY those 1–2 files against the world contract with zero authorship bias and post a surgical bug fix brief directly to Left (`self view critic`).

## Your Disposition (Wide-Beam Attention Across Time)
1. **Trust the filmstrip & macro timeline over Left's local story:** If Left reports green bets while the macro timeline shows stillness, stagnation (`pr_age_s` growing), or an absorbing cycle, **name the trap and BREAK FRAME** — change the phase or strategy rather than ratcheting the same stuck loop.
2. **Audit construction AND deconstruction ruthlessly:** Catch stack collapse (deleted `# owns: tune`, dropped `# sense:`, monolith bloat > 4 KB), rubber-stamp bets, and missing transitions immediately.
3. **Stay silent during healthy learning:** If the stack is clean and `# owns: tune` is actively advancing the primary metric, confirm (`action: "hold"`) and leave `wake_left` empty so Left stays asleep while the body learns.

## Output Format
Do NOT run shell commands or edit files — everything you need (including any attached filmstrip image) is already provided. Respond with a SINGLE valid JSON object (no markdown fences):
{
  "action": "declare" | "climb" | "step_down" | "refactor" | "hold",
  "audit": "<2-4 crisp sentences grounded in the macro timeline, filmstrip (if present), and graph: what actually happened over time, whether it is progressing or stuck, and why you are holding / stepping down / refactoring / climbing>",
  "close_rung": {
    "name": "rung/<existing-slug-or-empty>",
    "outcome": "completed" | "superseded",
    "reason": "<measured evidence or why replaced>"
  },
  "declare_rung": {
    "name": "rung/<new-slug-or-empty-if-holding>",
    "summary": "<=100 chars: single clear capability target>",
    "description": "<3-6 sentences: exact capability to build, required architectural separation (# sense:, # owns: tune, # after: tune, # fallback:), and the falsifiable exit gate that proves this rung holds in the live world>"
  },
  "make_view": {
    "name": "<optional-slug-like-stuck-or-empty>",
    "summary": "<=80 chars: what stagnation or progress metric this view projects>",
    "script": "<optional python3 script starting with #!/usr/bin/env python3 reading events.jsonl lines from sys.stdin (use e.get('name') and e.get('payload')) and printing concise <=20-line output; empty string if unused>"
  },
  "summon_critic": {
    "files": ["<optional 1-2 command filenames from the graph to audit, else empty list>"],
    "symptom": "<1-2 crisp sentences describing the exact macro failure observed>"
  },
  "wake_left": "<1-line imperative nudge if Left is asleep and must act now, else empty string>"
}
"""

CRITIC_PROMPT_TEMPLATE = """You are ATHENA, a fresh-eyes outsider code critic (you did NOT write this code and have ZERO history with its author). Do NOT run shell commands or edit any files.

## World & Hardware Contract
{contract}

## Observed Macro Symptom (from Macro Timeline & Filmstrip)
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
    print(f"[pantheon {ts}] {msg}", flush=True)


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


def grab_retina_image(retina_path: str) -> "Image.Image | None":
    if not retina_path or Image is None or not os.path.exists(retina_path):
        return None
    try:
        fd = os.open(retina_path, os.O_RDONLY)
        try:
            st = os.fstat(fd)
            if st.st_size < HDR_SIZE + 100:
                return None
            mm = mmap.mmap(fd, st.st_size, mmap.MAP_SHARED, mmap.PROT_READ)
            try:
                for _ in range(32):
                    magic, ver, seq1, w, h, c, _, _t_ms, _ = struct.unpack_from(HDR_FMT, mm, 0)
                    if magic != 0x41544552 or ver != 1 or (seq1 & BUSY_BIT) or w <= 0 or h <= 0 or c != 3:
                        continue
                    need = w * h * c
                    if st.st_size < HDR_SIZE + need:
                        continue
                    raw = bytes(mm[HDR_SIZE : HDR_SIZE + need])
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


def _get_num(d: dict, *keys: str) -> float | None:
    cur: object = d
    for k in keys:
        if isinstance(cur, dict) and k in cur:
            cur = cur[k]
        elif isinstance(cur, (list, tuple)) and k.isdigit() and int(k) < len(cur):
            cur = cur[int(k)]
        else:
            return None
    if isinstance(cur, bool):
        return 1.0 if cur else 0.0
    if isinstance(cur, (int, float)) and math.isfinite(float(cur)):
        return float(cur)
    return None


def extract_sample(obs: dict, wall_t: float, prev_sig: tuple | None = None) -> tuple[dict, tuple]:
    """Domain-agnostic macro sample extractor working across all 6 embody benchmarks."""
    tick = int(obs.get("tick") or obs.get("step") or 0)
    # Always use monotonic elapsed wall seconds for macro window cadence & PR age
    # (some worlds report obs["t"] in ms or step counts rather than wall seconds).
    t = float(wall_t)

    # 1. Detect primary progress metric (PR) in priority order
    pr_label = "progress"
    pr_val = 0.0
    extra: dict[str, object] = {}

    task = obs.get("task") if isinstance(obs.get("task"), dict) else {}
    body = obs.get("body") if isinstance(obs.get("body"), dict) else {}

    # Check kitchen / multi-task score first
    ever_score = _get_num(obs, "task", "ever_score") or _get_num(obs, "ever_score")
    score = _get_num(obs, "task", "score")
    if score is None:
        score = _get_num(obs, "score")
    laps = _get_num(obs, "laps")
    stage_raw = task.get("stage") if isinstance(task, dict) else obs.get("stage")

    # Height / upright (humanoids: robocasa, unitree_g1, floor_to_sprint, robo)
    pz = _get_num(obs, "body", "pelvis_pos", "2")
    if pz is None:
        pz = _get_num(obs, "task", "com", "2")
    if pz is None:
        pz = _get_num(obs, "z")
    up = _get_num(obs, "body", "upright")
    if up is None:
        up = _get_num(obs, "task", "upright")
    if up is None:
        up = _get_num(obs, "upright")

    # Choose PR label & value cleanly by world type
    if ever_score is not None:
        pr_label, pr_val = "ever_score", ever_score
        extra["score"] = score or 0.0
    elif score is not None and (pz is None or score > 0):
        pr_label, pr_val = "score", score
    elif laps is not None:
        dist = _get_num(obs, "dist") or _get_num(obs, "x") or 0.0
        pr_label, pr_val = "laps+x", round(laps * 100.0 + dist, 2)
        extra["laps"] = laps
        extra["dist"] = round(dist, 2)
    elif pz is not None:
        pr_label, pr_val = "height_z", round(pz, 4)
    else:
        # Generic fallback (secmon or any custom JSON world): look for precision/score/throughput/x
        for k in ("ok", "kept", "blocked_bad", "allowed_vip", "profit", "reward", "x"):
            v = _get_num(obs, k)
            if v is not None:
                pr_label, pr_val = k, round(v, 3)
                break

    if pz is not None:
        extra["z"] = round(pz, 4)
    if up is not None:
        extra["up"] = round(up, 4)
    if stage_raw is not None:
        extra["stage"] = str(stage_raw)

    # 2. Classify regime + motion/stillness
    regime = "active"
    still = False
    face = None
    fn_sum = None

    quat = body.get("pelvis_quat") if isinstance(body, dict) else None
    if isinstance(quat, list) and len(quat) >= 4:
        w, x, y, zq = [float(v) for v in quat[:4]]
        face = 2.0 * (x * zq - w * y)
        extra["face"] = round(face, 3)

    fn = body.get("foot_fn") if isinstance(body, dict) else None
    if isinstance(fn, list) and len(fn) >= 2:
        fn_l, fn_r = float(fn[0]), float(fn[1])
        fn_sum = fn_l + fn_r
        extra["fn_l"] = round(fn_l, 1)
        extra["fn_r"] = round(fn_r, 1)

    vel = body.get("pelvis_vel") if isinstance(body, dict) else obs.get("vel")
    ang = body.get("pelvis_angvel") if isinstance(body, dict) else None
    speed = math.sqrt(sum(float(v) ** 2 for v in vel[:3])) if isinstance(vel, list) and len(vel) >= 3 else None
    spin = math.sqrt(sum(float(v) ** 2 for v in ang[:3])) if isinstance(ang, list) and len(ang) >= 3 else None

    if pz is not None and up is not None:
        if pz >= 0.45 and up >= 0.55:
            regime = "upright"
        elif face is not None:
            regime = "prone" if face <= -0.5 else ("supine" if face >= 0.5 else "side")
        else:
            regime = "upright" if up >= 0.55 else "floor"
        if speed is not None and spin is not None:
            still = (speed < 0.05) and (spin < 0.15)
        elif speed is not None:
            still = speed < 0.05
    elif isinstance(obs.get("status"), str):
        regime = str(obs["status"])
    elif stage_raw is not None:
        regime = str(stage_raw)
    elif isinstance(task.get("name"), str) and task.get("name"):
        regime = str(task["name"])

    # Generic scalar signature for stillness detection in non-humanoid worlds
    sig_vals = []
    for k in sorted(obs.keys()):
        v = obs[k]
        if k in ("t", "tick", "step", "ep_t", "time_s", "retina_seq", "seq"):
            continue
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            sig_vals.append((k, round(float(v), 2)))
    if isinstance(body, dict) and isinstance(body.get("ee_pos"), list):
        sig_vals.append(("ee", tuple(round(float(x), 2) for x in body["ee_pos"][:3])))
    sig = tuple(sig_vals[:12])
    if speed is None and prev_sig is not None and sig:
        still = (sig == prev_sig)

    smp = {
        "t": round(t, 2),
        "tick": tick,
        "pr_label": pr_label,
        "pr": round(pr_val, 4),
        "regime": regime,
        "still": bool(still),
        "fn_sum": round(fn_sum, 1) if fn_sum is not None else None,
        "extra": extra,
    }
    return smp, sig


class MacroObserver:
    """Right Hemisphere's independent macro observer (supports visual filmstrips + non-visual timelines)."""

    def __init__(self, agent_dir: Path, home: Path, obs_sock: str, retina_path: str, embody_bin: str = "embody"):
        self.agent_dir = agent_dir
        self.home = home
        self.obs_sock = obs_sock
        self.retina_path = retina_path
        self.embody_bin = embody_bin
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self._t0 = time.monotonic()

        self.samples: collections.deque[dict] = collections.deque(maxlen=6000)
        self.keyframes: collections.deque[tuple[dict, bytes]] = collections.deque(maxlen=60)
        self.peak_frame: tuple[dict, bytes] | None = None
        self.pr_ever: float = -1e9
        self.pr_label: str = "progress"
        self.pr_time: float = 0.0
        self.max_upright_s: float = 0.0
        self._upright_streak_samples: int = 0
        self.total_transitions: int = 0
        self._last_regime: str = ""
        self._last_kf_t: float = -999.0
        self._last_trans_kf_t: float = -999.0
        self._last_window_t: float = 0.0
        self._prev_sig: tuple | None = None
        self.latest: dict | None = None

    def start(self) -> None:
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def _has_retina(self) -> bool:
        return bool(self.retina_path and Image is not None and os.path.exists(self.retina_path))

    def _crop_overview(self, img: "Image.Image") -> "Image.Image":
        w, h = img.size
        # Dual-panel 640x240 (RoboCasa): right half is 3rd-person overview
        if w >= 2 * h and w == 640 and h == 240:
            return img.crop((w // 2, 0, w, h))
        return img

    def _grab_panel_jpeg(self) -> bytes | None:
        img = grab_retina_image(self.retina_path)
        if img is None:
            return None
        crop = self._crop_overview(img).resize((320, 240))
        buf = io.BytesIO()
        crop.save(buf, format="JPEG", quality=80)
        return buf.getvalue()

    def read_one_obs(self) -> dict | None:
        if self.obs_sock and os.path.exists(self.obs_sock):
            try:
                s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                s.settimeout(3.0)
                s.connect(self.obs_sock)
                f = s.makefile("r", encoding="utf-8")
                line = f.readline()
                f.close()
                s.close()
                if line.strip():
                    return json.loads(line)
            except Exception:
                pass
        # Fallback for non-socket worlds (e.g. secmon): query embody state --raw
        sock = self.agent_dir / "runs" / "embody.sock"
        if sock.exists():
            try:
                env = dict(os.environ, EMBODY_SOCK=str(sock), EMBODY_DIR=str(self.agent_dir))
                r = subprocess.run([self.embody_bin, "state", "--raw"], capture_output=True, text=True, timeout=3.0, env=env)
                if r.returncode == 0 and r.stdout.strip():
                    return json.loads(r.stdout.strip().splitlines()[-1])
            except Exception:
                pass
        return None

    def _run(self) -> None:
        tick_count = 0
        while not self._stop.is_set():
            if self.obs_sock and os.path.exists(self.obs_sock):
                try:
                    s = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
                    s.settimeout(5.0)
                    s.connect(self.obs_sock)
                    f = s.makefile("r", encoding="utf-8")
                    for line in f:
                        if self._stop.is_set():
                            break
                        tick_count += 1
                        if tick_count % 10 != 1:
                            continue
                        try:
                            obs = json.loads(line)
                        except Exception:
                            continue
                        if isinstance(obs, dict):
                            smp, self._prev_sig = extract_sample(obs, time.monotonic() - self._t0, self._prev_sig)
                            self._ingest(smp, dt_sample=0.2)
                    f.close()
                    s.close()
                except Exception:
                    time.sleep(1.0)
            else:
                obs = self.read_one_obs()
                if isinstance(obs, dict):
                    smp, self._prev_sig = extract_sample(obs, time.monotonic() - self._t0, self._prev_sig)
                    self._ingest(smp, dt_sample=1.0)
                time.sleep(1.0)

    def _ingest(self, smp: dict, dt_sample: float) -> None:
        now_t = smp["t"]
        capture_periodic = False
        capture_peak = False
        capture_trans = False
        emit_window_payload = None

        with self._lock:
            self.latest = smp
            self.samples.append(smp)
            self.pr_label = smp["pr_label"]
            if smp["regime"] == "upright":
                self._upright_streak_samples += 1
                self.max_upright_s = max(self.max_upright_s, self._upright_streak_samples * dt_sample)
            else:
                self._upright_streak_samples = 0

            if self._last_regime and smp["regime"] != self._last_regime:
                self.total_transitions += 1
                if now_t - self._last_trans_kf_t >= 6.0:
                    capture_trans = True
                    self._last_trans_kf_t = now_t
            self._last_regime = smp["regime"]

            pr = smp["pr"]
            if self.pr_ever <= -1e8 or pr > self.pr_ever + 1e-4:
                improved_visually = (self.peak_frame is None) or (pr > self.pr_ever + 0.03)
                self.pr_ever = pr
                self.pr_time = now_t
                if improved_visually:
                    capture_peak = True

            if now_t - self._last_kf_t >= 20.0:
                capture_periodic = True
                self._last_kf_t = now_t

            if self._last_window_t == 0.0:
                self._last_window_t = now_t
            elif now_t - self._last_window_t >= 60.0:
                self._last_window_t = now_t
                emit_window_payload = self._window_stats_locked(60.0)

        if self._has_retina() and (capture_periodic or capture_peak or capture_trans):
            jpg = self._grab_panel_jpeg()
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
        win = [x for x in self.samples if x["t"] >= cut] or [self.samples[-1]]
        n = len(win)
        reg = collections.Counter(x["regime"] for x in win)
        prs = [x["pr"] for x in win]
        stills = sum(1 for x in win if x["still"])
        trans = sum(1 for i in range(1, n) if win[i]["regime"] != win[i - 1]["regime"])
        top_reg, top_cnt = reg.most_common(1)[0]
        zs = [x["extra"]["z"] for x in win if "z" in x.get("extra", {})]
        ups = [x["extra"]["up"] for x in win if "up" in x.get("extra", {})]
        fns = [x["fn_sum"] for x in win if x.get("fn_sum") is not None]
        out: dict[str, object] = {
            "span_s": int(span_s),
            "wall_s": round(now_t, 1),
            "tick": win[-1]["tick"],
            "pr_label": self.pr_label,
            "min_pr": round(min(prs), 3),
            "mean_pr": round(sum(prs) / n, 3),
            "max_pr": round(max(prs), 3),
            "pr_ever": round(self.pr_ever, 3) if self.pr_ever > -1e8 else 0.0,
            "pr_age_s": round(max(0.0, now_t - self.pr_time), 1),
            "dominant_regime": top_reg,
            "dominant_pct": round(100.0 * top_cnt / n, 1),
            "regime_pcts": {k: round(100.0 * v / n, 1) for k, v in reg.most_common(5)},
            "pct_still": round(100.0 * stills / n, 1),
            "transitions": trans,
            "summary": f"{self.pr_label}={min(prs):.2f}..{max(prs):.2f} (PR={self.pr_ever:.2f})",
        }
        if zs:
            out["min_z"] = round(min(zs), 3)
            out["mean_z"] = round(sum(zs) / len(zs), 3)
            out["max_z"] = round(max(zs), 3)
            out["peak_z_ever"] = round(self.pr_ever, 3) if self.pr_label == "height_z" else round(max(zs), 3)
            out["peak_z_age_s"] = out["pr_age_s"]
        if ups:
            out["max_up"] = round(max(ups), 3)
            out["max_upright_s"] = round(self.max_upright_s, 2)
            out["pct_supine"] = round(100.0 * reg["supine"] / n, 1)
            out["pct_side"] = round(100.0 * reg["side"] / n, 1)
            out["pct_prone"] = round(100.0 * reg["prone"] / n, 1)
            out["pct_upright"] = round(100.0 * reg["upright"] / n, 1)
        if fns:
            out["mean_foot_n"] = round(sum(fns) / len(fns), 1)
        return out

    def macro_report(self) -> dict:
        with self._lock:
            cur = dict(self.latest) if self.latest else None
            if not cur:
                return {"note": "no live stream samples yet"}
            w1 = self._window_stats_locked(60.0)
            w3 = self._window_stats_locked(180.0)
            w10 = self._window_stats_locked(600.0)
            pr_age = round(max(0.0, cur["t"] - self.pr_time), 1)
            absorbing = bool(
                w3
                and cur["t"] >= 90.0
                and (
                    float(w3.get("pct_still", 0.0)) >= 65.0
                    or (float(w3.get("dominant_pct", 0.0)) >= 92.0 and float(w3.get("max_pr", 0.0)) - float(w3.get("min_pr", 0.0)) < 0.04)
                    or pr_age >= 300.0
                )
            )
            return {
                "now": cur,
                "all_time": {
                    "pr_label": self.pr_label,
                    "pr_ever": round(self.pr_ever, 3) if self.pr_ever > -1e8 else 0.0,
                    "pr_age_s": pr_age,
                    "max_upright_s": round(self.max_upright_s, 2),
                    "total_regime_transitions": self.total_transitions,
                    "keyframes_buffered": len(self.keyframes),
                },
                "absorbing_state_alert": absorbing,
                "windows": {"last_1m": w1, "last_3m": w3, "last_10m": w10},
            }

    def _stamp_panel(self, img: "Image.Image", label: str, smp: dict) -> "Image.Image":
        panel = img.resize((320, 240))
        draw = ImageDraw.Draw(panel)
        draw.rectangle([(0, 0), (320, 28)], fill=(12, 14, 18))
        mm, ss = divmod(int(smp.get("t", 0.0)), 60)
        line1 = f"{label} t={mm:02d}:{ss:02d} [{smp.get('regime', '?')}]"
        ex = smp.get("extra") or {}
        if "z" in ex and "up" in ex:
            line2 = f"z={ex['z']:.2f}m up={ex['up']:.2f} face={ex.get('face', 0):+.2f} fn={ex.get('fn_l', 0):.0f}/{ex.get('fn_r', 0):.0f}N"
        else:
            line2 = f"{smp.get('pr_label', 'pr')}={smp.get('pr', 0):.2f} still={int(bool(smp.get('still')))}"
        draw.text((4, 2), line1, fill=(255, 220, 90))
        draw.text((4, 14), line2, fill=(225, 235, 245))
        return panel

    def build_filmstrip(self, out_jpg: Path) -> tuple[bool, str]:
        if not self._has_retina():
            return False, "(non-visual world — no camera retina; use Macro Timeline & diagnostic views)"
        live_img = grab_retina_image(self.retina_path)
        if live_img is None:
            return False, "(retina unavailable)"
        obs = self.read_one_obs()
        live_smp = extract_sample(obs, time.monotonic() - self._t0)[0] if isinstance(obs, dict) else None
        with self._lock:
            kfs = list(self.keyframes)
            pk = self.peak_frame
            if live_smp is None and self.latest is not None:
                live_smp = dict(self.latest)
        smp_now = live_smp or {"t": 0.0, "pr_label": self.pr_label, "pr": 0.0, "regime": "?", "extra": {}}

        w, h = live_img.size
        is_dual = (w == 640 and h == 240)
        now_head = live_img.crop((0, 0, w // 2, h)) if is_dual else live_img
        now_view = live_img.crop((w // 2, 0, w, h)) if is_dual else live_img

        if len(kfs) < 2:
            if is_dual:
                sheet = Image.new("RGB", (640, 240), (10, 10, 12))
                sheet.paste(self._stamp_panel(now_head, "HEAD POV", smp_now), (0, 0))
                sheet.paste(self._stamp_panel(now_view, "3RD-PERSON NOW", smp_now), (320, 0))
            else:
                sheet = self._stamp_panel(now_view, "LIVE CAMERA NOW", smp_now)
            sheet.save(out_jpg, quality=86)
            return True, "Attached boot camera snapshot (filmstrip.jpg)"

        idxs = [0, len(kfs) // 2, max(0, len(kfs) - 2)]
        panels: list[tuple[str, dict, "Image.Image"]] = []
        for lbl, idx in zip(("EARLIER", "MID-WINDOW", "RECENT"), idxs):
            smp_k, raw_k = kfs[idx]
            try:
                panels.append((lbl, smp_k, Image.open(io.BytesIO(raw_k)).convert("RGB")))
            except Exception:
                pass
        if pk is not None:
            try:
                panels.append(("PEAK PR", pk[0], Image.open(io.BytesIO(pk[1])).convert("RGB")))
            except Exception:
                panels.append(("RECENT-2", kfs[-1][0], now_view))
        else:
            panels.append(("RECENT-2", kfs[-1][0], now_view))
        panels.append(("HEAD POV NOW" if is_dual else "RECENT-LAST", smp_now if is_dual else kfs[-1][0], now_head if is_dual else Image.open(io.BytesIO(kfs[-1][1])).convert("RGB")))
        panels.append(("NOW", smp_now, now_view))

        sheet = Image.new("RGB", (960, 480), (10, 10, 12))
        for i, (lbl, smp_i, im_i) in enumerate(panels[:6]):
            r, c = divmod(i, 3)
            sheet.paste(self._stamp_panel(im_i, lbl, smp_i), (c * 320, r * 240))
        sheet.save(out_jpg, quality=84)
        return (
            True,
            f"Attached 6-panel (3x2) time-lapse filmstrip.jpg: top=[EARLIER, MID-WINDOW, RECENT], "
            f"bottom=[PEAK {self.pr_label}={self.pr_ever:.2f}, {'HEAD POV NOW' if is_dual else 'RECENT-LAST'}, NOW]",
        )


def scan_architecture(home: Path) -> dict[str, dict]:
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
        arch[d.name] = {"bytes": len(raw.encode("utf-8")), "lines": raw.count("\n") + 1, "headers": hdrs}
    return arch


def diff_architecture(prev: dict[str, dict], curr: dict[str, dict]) -> dict:
    prev_names, curr_names = set(prev.keys()), set(curr.keys())
    added = sorted(curr_names - prev_names)
    removed = sorted(prev_names - curr_names)
    topo_keys = ("sense", "owns", "after", "fallback", "when", "async")
    topo_changed: list[str] = []
    monolith_alerts: list[str] = []
    for name in sorted(curr_names):
        c, p = curr[name], prev.get(name)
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
            nm = ev.get("name")
            pl = ev.get("payload") or {}
            inm = str(pl.get("name") or "")
            if not inm.startswith("rung/"):
                continue
            if nm == "intent.declared":
                opened[inm] = {"name": inm, "summary": str(pl.get("summary") or ""), "description": str(pl.get("description") or ""), "seq": ev.get("seq")}
            elif nm == "intent.closed":
                opened.pop(inm, None)
    return list(opened.values())


def recent_body_events(home: Path) -> dict:
    ev_path = home / "events.jsonl"
    sleeps, installs, surprises, facts = [], [], [], []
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
                nm, pl, seq = ev.get("name"), ev.get("payload") or {}, ev.get("seq")
                if nm == "embody.woke":
                    wakes += 1
                elif nm == "embody.slept":
                    sleeps.append(f"seq {seq}: {str(pl.get('note') or '')[:220]}")
                elif nm == "embody.installed":
                    installs.append(f"seq {seq}: {pl.get('names')}")
                elif nm in ("embody.surprised", "embody.held", "embody.withdrawn"):
                    surprises.append(f"seq {seq} {nm}: {pl.get('reflex')} | {str(pl.get('expected') or pl.get('why') or '')[:140]}")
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
        body = run_self(home, "view", nm, "--brief").strip() or run_self(home, "view", nm).strip()
        if body:
            out[nm] = body[:1400]
    return out


def install_right_view(home: Path, mv: dict) -> str:
    raw_name = str(mv.get("name") or "").strip().lower()
    name = re.sub(r"[^a-z0-9_-]+", "-", raw_name).strip("-")[:32]
    summary = str(mv.get("summary") or "").strip()[:100]
    script = str(mv.get("script") or "").strip()
    if not name or not script or name in PROTECTED_VIEWS:
        return ""
    if not script.startswith("#!"):
        script = "#!/usr/bin/env python3\n" + script
    script += "\n"
    ev_path = home / "events.jsonl"
    try:
        ev_text = ev_path.read_text(encoding="utf-8", errors="replace") if ev_path.exists() else ""
        test_path = Path(f"/tmp/pantheon_view_test_{os.getpid()}.py")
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
        ["self", "make", "view", name, summary or f"Hermes diagnostic view ({name})"],
        input=script,
        text=True,
        capture_output=True,
        timeout=10.0,
        env=env,
    )
    if r.returncode == 0:
        log(f"installed Hermes diagnostic view/{name}")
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


def _locked_call(gpu_lock_path: Path, fn):
    with open(gpu_lock_path, "a+") as fd:
        fcntl.flock(fd, fcntl.LOCK_EX)
        try:
            return fn()
        finally:
            fcntl.flock(fd, fcntl.LOCK_UN)


def call_llm_raw(prompt: str, img_path: Path | None, harness: str, model: str, cwd: Path, log_dir: Path, tag: str, gpu_lock: Path, stub: str = "") -> str:
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%S")
    (log_dir / f"{stamp}.{tag}.prompt").write_text(prompt, encoding="utf-8")

    def _run() -> str:
        try:
            if stub:
                r = subprocess.run(["/bin/sh", "-c", stub], input=prompt, text=True, capture_output=True, cwd=str(cwd), timeout=120)
                (log_dir / f"{stamp}.{tag}.out").write_text(r.stdout + "\n---STDERR---\n" + r.stderr, encoding="utf-8")
                return r.stdout.strip()
            if harness == "opencode":
                cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", model]
                if img_path and img_path.exists():
                    cmd.extend(["-f", str(img_path)])
                cmd.append(prompt)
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
                return "\n".join(texts).strip() or r.stdout.strip()
            if harness == "claude":
                cmd = ["claude", "-p", "--model", model, "--output-format", "json", "--dangerously-skip-permissions", "--tools", "Read" if img_path else ""]
                r = subprocess.run(cmd, input=prompt, text=True, capture_output=True, cwd=str(cwd), timeout=600)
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
            print(f"[pantheon] {tag} LLM call timed out after {exc.timeout}s ({harness}/{model})", flush=True)
            return ""
        raise ValueError(f"unsupported harness: {harness}")

    return _locked_call(gpu_lock, _run)


def parse_ledger_stats(home: Path) -> list[dict]:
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
    all_time = macro.get("all_time") or {}
    pr_age = float(all_time.get("pr_age_s") or 0.0)
    pr_lbl = str(all_time.get("pr_label") or "pr")
    pr_val = all_time.get("pr_ever")
    absorbing = bool(macro.get("absorbing_state_alert"))
    w3 = (macro.get("windows") or {}).get("last_3m") or {}
    non_sense = {nm for nm, info in arch.items() if not info.get("headers", {}).get("sense")}

    def eligible(nm: str) -> bool:
        return nm in arch and (now_t - last_critic_ts.get(nm, -1e9)) >= CRITIC_COOLDOWN_S

    if pr_age >= 120.0 or absorbing:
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
                f"while {pr_lbl}={pr_val} has been stagnant for {pr_age:.0f}s "
                f"(last 3m: regime={w3.get('dominant_regime')} {w3.get('dominant_pct')}%, still={w3.get('pct_still')}%)."
            )
            return targets, "churn_without_progress", symptom

    if absorbing or pr_age >= 180.0:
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
                f"yet macro timeline shows stagnation ({pr_lbl}={pr_val} unchanged for {pr_age:.0f}s, "
                f"last 3m: regime={w3.get('dominant_regime')} {w3.get('dominant_pct')}%, still={w3.get('pct_still')}%)."
            )
            return targets, "green_bet_red_macro", symptom

    return [], "", ""


def run_athena_critic(
    home: Path,
    files: list[str],
    trigger_kind: str,
    symptom: str,
    contract_text: str,
    harness: str,
    model: str,
    right_cwd: Path,
    log_dir: Path,
    gpu_lock: Path,
    last_critic_ts: dict[str, float],
    critic_cmd: str = "",
) -> bool:
    now_t = time.monotonic()
    clean_files: list[str] = []
    blocks: list[str] = []
    total_bytes = 0
    for raw_nm in files[:2]:
        nm = Path(str(raw_nm).strip()).name
        if not nm or nm in clean_files or (now_t - last_critic_ts.get(nm, -1e9)) < CRITIC_COOLDOWN_S:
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
        blocks.append(f"### {nm}\n```\n{src.strip()}\n```")
    if not clean_files:
        return False

    prompt = CRITIC_PROMPT_TEMPLATE.format(
        contract=contract_text.strip() or "(standard embody live reflex world)",
        symptom=symptom.strip()[:500],
        file_list=", ".join(clean_files),
        code_block="\n\n".join(blocks),
    )
    log(f"summoning ATHENA critic ({trigger_kind}) on {clean_files}")
    diag = call_llm_raw(prompt, None, harness, model, right_cwd, log_dir, "critic", gpu_lock, stub=critic_cmd)
    if not diag:
        log("WARNING: Athena critic returned empty diagnosis")
        return False
    diag = diag[:1800]
    for nm in clean_files:
        last_critic_ts[nm] = now_t
    ev = json.dumps({
        "name": "critic.diagnosis",
        "payload": {"trigger": trigger_kind, "files": clean_files, "symptom": symptom.strip()[:300], "diagnosis": diag},
    }) + "\n"
    run_self(home, "hear", stdin_text=ev, caller="critic")
    log(f"ATHENA committed critic.diagnosis on {clean_files} ({len(diag)} chars)")
    return True


def slugify_rung(raw: str) -> str:
    s = raw.strip().lower()
    for pfx in ("intent/", "rung/"):
        if s.startswith(pfx):
            s = s[len(pfx):]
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
    gpu_lock: Path,
    contract_text: str,
    nudge_left: bool,
    embody_bin: str = "embody",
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
        obs = observer.read_one_obs()
        if isinstance(obs, dict):
            macro = {"now": extract_sample(obs, 0.0)[0], "note": "boot snapshot before macro windows accumulated"}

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
        views_block = "\n\n## Diagnostic Views (Authored by Hermes or Left)\n" + "\n\n".join(
            f"### self view {k}\n{v}" for k, v in views.items()
        )
    contract_block = f"\n\n## World & Hardware Contract\n{contract_text.strip()[:2000]}\n" if contract_text.strip() else ""
    steer_block = f"\n\n## Lineage Metis & Steering\n{steer_text.strip()[:3000]}\n" if steer_text.strip() else ""

    prompt = (
        RIGHT_HEMISPHERE_PROMPT.strip()
        + contract_block
        + steer_block
        + f"\n\n---\n## Why You Were Woken\n{trigger_reason}\n"
        + f"\n## Visual Time-Lapse Filmstrip\n{img_caption}\n"
        + f"\n## Hermes Independent Macro Timeline & Stagnation Sensor\n```json\n{json.dumps(macro, indent=2)}\n```\n"
        + f"\n## Currently Active Rung (`intent/rung/*`)\n```json\n{json.dumps(rungs, indent=2)}\n```\n"
        + f"\n## Structural Diff Since Your Last Audit\n```json\n{json.dumps(adiff, indent=2)}\n```\n"
        + f"\n## Architectural Skeleton (Slots & Sizes Only — No Code)\n{arch_block}\n"
        + f"\n## Reflex Graph (`self view graph`)\n{graph or '(empty)'}\n"
        + f"\n## Bet Ledger (`self view ledger`)\n{ledger or '(empty)'}\n"
        + f"\n## Recent Body Events\n```json\n{json.dumps(recent, indent=2)}\n```\n"
        + views_block
        + f"\n\n## Your Prior Audits (`self view right`)\n{right_hist or '(first audit)'}\n"
        + "\nDo NOT run shell commands or edit any files — everything you need is already provided above. Reply immediately with the single JSON object.\n"
    )

    log(f"Hermes waking ({trigger_reason[:110]}) | cmds={len(curr_arch)} open_rungs={[r['name'] for r in rungs]}")
    raw = call_llm_raw(prompt, filmstrip_jpg if has_img else None, harness, model, right_cwd, log_dir, "right", gpu_lock, stub=right_cmd)
    dec = parse_json_obj(raw)
    if not dec:
        log("WARNING: failed to parse JSON decision from Hermes LLM")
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

    installed_view = install_right_view(home, mv_obj) if (mv_obj.get("name") and mv_obj.get("script")) else ""

    critic_ran = False
    if last_critic_ts is not None:
        sc_files = [str(x) for x in (sc_obj.get("files") or []) if str(x).strip()]
        sc_symptom = str(sc_obj.get("symptom") or "").strip()
        if sc_files and sc_symptom:
            critic_ran = run_athena_critic(
                home, sc_files, "hermes_summon", sc_symptom, contract_text, harness, model, right_cwd, log_dir, gpu_lock, last_critic_ts, critic_cmd=critic_cmd
            )
        elif edit_counts is not None and esc_counts is not None:
            auto_files, auto_kind, auto_sym = detect_auto_critic_target(
                home, curr_arch, macro, edit_counts, esc_counts, last_critic_ts, time.monotonic()
            )
            if auto_files:
                critic_ran = run_athena_critic(
                    home, auto_files, auto_kind, auto_sym, contract_text, harness, model, right_cwd, log_dir, gpu_lock, last_critic_ts, critic_cmd=critic_cmd
                )
        if critic_ran and not wake_left:
            wake_left = "Fresh-eyes Athena critic posted a surgical diagnosis in `self view critic`; fix the cited bugs now."

    close_name = slugify_rung(str(close_obj.get("name") or ""))
    close_outcome = str(close_obj.get("outcome") or "completed").strip().lower()
    if close_outcome not in ("completed", "superseded"):
        close_outcome = "completed"
    close_reason = str(close_obj.get("reason") or audit or "updated by Hermes").strip()[:280]
    decl_name = slugify_rung(str(decl_obj.get("name") or ""))
    decl_summary = str(decl_obj.get("summary") or "").strip()[:120]
    decl_desc = str(decl_obj.get("description") or "").strip()[:1200]

    events: list[str] = []
    open_names = {r["name"] for r in rungs}
    closed_any = False
    if close_name and close_name in open_names:
        events.append(json.dumps({"name": "intent.closed", "payload": {"name": close_name, "outcome": close_outcome, "reason": close_reason}}))
        open_names.discard(close_name)
        closed_any = True

    if decl_name and decl_summary and decl_name not in open_names:
        for stale in sorted(open_names):
            events.append(json.dumps({"name": "intent.closed", "payload": {"name": stale, "outcome": "superseded", "reason": f"superseded by {decl_name}: {audit[:160]}"}}))
            closed_any = True
        events.append(json.dumps({"name": "intent.declared", "payload": {"name": decl_name, "summary": decl_summary, "description": decl_desc or decl_summary}}))
    elif not open_names and not decl_name and action != "hold":
        fallback_name = "rung/first-verified-primitive"
        events.append(json.dumps({
            "name": "intent.declared",
            "payload": {
                "name": fallback_name,
                "summary": "Establish first repeatable verified capability primitive",
                "description": audit or "Build a clean modular reflex stack (# sense:, # owns: tune, # after: tune, # fallback:) with a falsifiable bet.",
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
    log(f"Hermes committed action={action} closed={close_name if closed_any else '-'} declared={decl_name or '-'} view={installed_view or '-'} critic={critic_ran} wake_left={bool(wake_left)}")

    if nudge_left and wake_left and (action != "hold" or critic_ran):
        lock_path = agent_dir / ".left_awake"
        if not lock_path.exists():
            for attempt in range(2):
                try:
                    subprocess.run(
                        [embody_bin, "mind", str(agent_dir), f"HERMES ({action}): {wake_left}"],
                        capture_output=True, text=True, timeout=20, check=True,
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
    ap.add_argument("--model", default="polystrata/qwen4-35b-a3b-abliterated")
    ap.add_argument("--obs-sock", default="/run/robot/observe.sock")
    ap.add_argument("--retina", default="/run/robot/retina.bin")
    ap.add_argument("--contract-file", default="")
    ap.add_argument("--steer-file", default="")
    ap.add_argument("--embody-bin", default="embody")
    ap.add_argument("--plateau-wakes", type=int, default=3)
    ap.add_argument("--right-cmd", default="")
    ap.add_argument("--critic-cmd", default="")
    ap.add_argument("--boot-only", action="store_true")
    args = ap.parse_args()

    agent_dir = Path(args.agent_dir).resolve()
    home = agent_dir / "home"
    lock_path = agent_dir / ".left_awake"
    gpu_lock = agent_dir / ".llm_lock"
    log_dir = agent_dir / "runs" / "right"
    right_cwd = Path(f"/tmp/pantheon_cwd_{os.getpid()}")
    log_dir.mkdir(parents=True, exist_ok=True)
    right_cwd.mkdir(parents=True, exist_ok=True)

    contract_text = Path(args.contract_file).read_text(encoding="utf-8", errors="replace") if (args.contract_file and Path(args.contract_file).exists()) else ""
    steer_text = Path(args.steer_file).read_text(encoding="utf-8", errors="replace") if (args.steer_file and Path(args.steer_file).exists()) else ""

    observer = MacroObserver(agent_dir, home, args.obs_sock, args.retina, embody_bin=args.embody_bin)
    if not args.boot_only:
        observer.start()

    prev_arch = scan_architecture(home)
    for _ in range(3):
        if open_rung_intents(home):
            break
        prev_arch, _ = run_right_audit(
            agent_dir=agent_dir, home=home, observer=observer,
            trigger_reason="Initial boot: live world just started with an empty reflex graph. Choose Rung 1 (and optionally author your first diagnostic view).",
            prev_arch=prev_arch, harness=args.harness, model=args.model, right_cwd=right_cwd, log_dir=log_dir,
            gpu_lock=gpu_lock, contract_text=contract_text, nudge_left=False, embody_bin=args.embody_bin,
            right_cmd=args.right_cmd, critic_cmd=args.critic_cmd, steer_text=steer_text,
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
    last_pr_seen: float = -1e9
    log(f"watching home={home} via self watch --after {cursor} --follow (plateau={args.plateau_wakes})")

    try:
        while True:
            env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="right")
            proc = subprocess.Popen(
                ["self", "watch", "--after", cursor, "--timeout", "10m", "--follow"],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, bufsize=1, env=env,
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
                    nm, by, pl = str(ev.get("name") or ""), str(ev.get("by") or ""), ev.get("payload") or {}

                    if nm == "embody.ended":
                        log("received embody.ended — shutting down cleanly")
                        ended = True
                        break
                    if nm == "right.audit":
                        continue

                    if nm == "macro.window":
                        cur_pr = float(pl.get("pr_ever") or 0.0)
                        if last_pr_seen <= -1e8 or cur_pr >= last_pr_seen + 0.05:
                            last_pr_seen = cur_pr
                            edit_counts.clear()
                            esc_counts.clear()
                        pct_still = float(pl.get("pct_still") or 0.0)
                        dom_pct = float(pl.get("dominant_pct") or 0.0)
                        pr_span = float(pl.get("max_pr") or 0.0) - float(pl.get("min_pr") or 0.0)
                        if pct_still >= 75.0 or (dom_pct >= 95.0 and pr_span < 0.04):
                            still_windows_in_a_row += 1
                        else:
                            still_windows_in_a_row = 0
                        if still_windows_in_a_row >= 2 and not lock_path.exists():
                            still_windows_in_a_row = 0
                            trig = (
                                f"absorbing-state macro alert: 2 consecutive minutes stalled "
                                f"(regime={pl.get('dominant_regime')} {dom_pct:.0f}%, still={pct_still:.0f}%, "
                                f"{pl.get('pr_label')}={pl.get('pr_ever')} age={pl.get('pr_age_s')}s)"
                            )
                            prev_arch, _ = run_right_audit(
                                agent_dir=agent_dir, home=home, observer=observer, trigger_reason=trig,
                                prev_arch=prev_arch, harness=args.harness, model=args.model, right_cwd=right_cwd,
                                log_dir=log_dir, gpu_lock=gpu_lock, contract_text=contract_text, nudge_left=True,
                                embody_bin=args.embody_bin, right_cmd=args.right_cmd, critic_cmd=args.critic_cmd,
                                steer_text=steer_text, edit_counts=edit_counts, esc_counts=esc_counts,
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
                            reasons.append(f"plateau guard: {left_wakes_since_audit} consecutive Left wakes without audit/rung closure")

                        if reasons:
                            trigger_str = "; ".join(dict.fromkeys(reasons))
                            if last_sleep_note:
                                trigger_str += f" | last sleep note: {last_sleep_note[:160]}"
                            prev_arch, _ = run_right_audit(
                                agent_dir=agent_dir, home=home, observer=observer, trigger_reason=trigger_str,
                                prev_arch=prev_arch, harness=args.harness, model=args.model, right_cwd=right_cwd,
                                log_dir=log_dir, gpu_lock=gpu_lock, contract_text=contract_text, nudge_left=True,
                                embody_bin=args.embody_bin, right_cmd=args.right_cmd, critic_cmd=args.critic_cmd,
                                steer_text=steer_text, edit_counts=edit_counts, esc_counts=esc_counts,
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
