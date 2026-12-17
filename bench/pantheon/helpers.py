#!/usr/bin/env python3
"""Shared domain-free Pantheon (Hephaestus + Hermes + Athena) helpers for all embody benchmarks."""
from __future__ import annotations

import os
import shlex
import subprocess
from pathlib import Path

PANTHEON_DIR = Path(__file__).resolve().parent
REPO = PANTHEON_DIR.parent.parent
LESSONS_DIR = REPO / "lessons"

LEFT_HEMISPHERE_ROLE = """## Your Role: LEFT HEMISPHERE (Hephaestus — Real-Time Reflex Writer & Mechanics Craftsman)

You share this body across `self` with two complementary minds inhabiting **different worlds**:
- **Right Hemisphere (Hermes — Macro Gestalt & Time Strategist):** Sees time-lapse visual filmstrips (when visual), rolling `1m/3m/10m` macro timelines (`macro.window`), and read-only diagnostic `self view`s it authors (`view/right` + custom `view/*`). Hermes owns the ladder (`intent/rung/*`) and catches absorbing states across time.
- **Fresh-Eyes Code Critic (Athena — `self view critic`):** Wakes statelessly when a reflex churns without macro progress, shows green bets with red macro progress, or is summoned by Hermes — posting surgical code/contract bug diagnoses directly into `self view critic`. Always read and fix Athena's findings before blindly tweaking scalars!
- **YOUR world** is **high-frequency live mechanics, telemetry, and craft** (`body/commands/`, `embody probe/replay/apply`, `# owns: tune`). You own relentless execution on the active rung.

### How You Work
1. **Execute the active `intent/rung/*` relentlessly:** Read the active rung, `self view critic` (if present), and `self view right` first. Focus 100% of this wake on building, debugging, or proving THAT rung — do not abandon it for a giant brittle monolith.
2. **Keep the reflex hierarchy clean and modular (never collapse into a monolith):**
   - Separate perception / live state & mode extraction (`# sense:`, plus `work/embody_vision.h` for fast C vision when `/run/robot/retina.bin` exists), bottom-up continuous adaptation (`# owns: tune` w/ `# fallback:`), focused single-responsibility action/motor reflexes (`# after: tune`), and automatic safety recovery (`# fallback:`).
   - Any structural add/retire/re-slot automatically wakes Hermes to audit your architecture — keep each reflex small (`< 4 KB`), single-purpose, and honest.
3. **Let `# owns: tune` grind continuous parameters while you sleep:** Never waste wake turns hand-tweaking continuous scalars one trial at a time when a `# owns: tune` resident can score live attempts continuously while you sleep. Use schema-safe `.get()` defaults when loading persisted tuner state so edits never crash.
4. **Stake real falsifiable bets & avoid absorbing states:** Every active reflex must carry a real falsifiable bet (`expect` / `# hold:`) tied to physical/world outcomes (never clock-only or already-true rubber stamps). Never let a braking/idle/fallback reflex trap the body motionless or cycling without progress.
5. **Sleep cleanly with receipts:** After `embody check` → `embody apply`, call `embody sleep "<active rung, exact measured telemetry/bet receipt, whether exit gate is met or what `# owns: tune` is now searching>"`. Do NOT close `intent/rung/*` yourself — report verified exit-gate evidence and Hermes will climb to the next rung.
"""

VIEW_RIGHT_SCRIPT = """#!/usr/bin/env python3
import json, sys

rungs = {}
audits = []
macros = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except Exception:
        continue
    nm = ev.get("name")
    pl = ev.get("payload") or {}
    if nm == "intent.declared" and str(pl.get("name") or "").startswith("rung/"):
        rungs[pl["name"]] = pl
    elif nm == "intent.closed" and str(pl.get("name") or "").startswith("rung/"):
        rungs.pop(pl["name"], None)
    elif nm == "right.audit":
        audits.append((ev.get("seq"), str(ev.get("occurred_at") or "")[11:19], pl))
    elif nm == "macro.window":
        macros.append(pl)

print("=== ACTIVE RUNG (owned by Right Hemisphere / Hermes) ===")
if not rungs:
    print("(none open yet)")
else:
    for k, v in rungs.items():
        print(f"- intent/{k}: {v.get('summary', '')}")
        desc = str(v.get("description") or "").strip()
        if desc:
            print(f"  {desc}")

if macros:
    m = macros[-1]
    print(f"\\n=== LATEST MACRO WINDOW (t={m.get('wall_s')}s) ===")
    print(f"  pr={m.get('pr_label')}={m.get('pr_ever')} (age={m.get('pr_age_s')}s) | regime={m.get('dominant_regime')} {m.get('dominant_pct')}% | still={m.get('pct_still')}% | summary={m.get('summary', '')}")

print("\\n=== RIGHT HEMISPHERE AUDITS (latest 8) ===")
if not audits:
    print("(no audits yet)")
else:
    for seq, ts, pl in audits[-8:]:
        act = pl.get("action", "?")
        cl = pl.get("closed") or "-"
        op = pl.get("declared") or "-"
        mv = pl.get("made_view") or ""
        mv_tag = f" view={mv}" if mv else ""
        aud = str(pl.get("audit") or "").strip()
        print(f"- [seq {seq} {ts}] {act} | close={cl} open={op}{mv_tag}")
        if aud:
            print(f"  {aud}")
"""

VIEW_CRITIC_SCRIPT = """#!/usr/bin/env python3
import json, sys

diags = []
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    try:
        ev = json.loads(line)
    except Exception:
        continue
    if ev.get("name") == "critic.diagnosis":
        diags.append((ev.get("seq"), str(ev.get("occurred_at") or "")[11:19], ev.get("payload") or {}))

if not diags:
    print("(no fresh-eyes Athena diagnoses yet)")
else:
    print("=== LATEST ATHENA FRESH-EYES CODE DIAGNOSES (last 3) ===")
    for seq, ts, pl in diags[-3:]:
        files = ", ".join(pl.get("files") or [])
        trig = pl.get("trigger", "?")
        sym = str(pl.get("symptom") or "").strip()
        diag = str(pl.get("diagnosis") or "").strip()
        print(f"\\n--- [seq {seq} {ts}] trigger={trig} files=[{files}] ---")
        if sym:
            print(f"Symptom: {sym}")
        print(diag)
"""


def left_mind_script(harness: str, model: str, wake_turns: int, agent_dir_in_box: str = "/home/agent/work/agent") -> str:
    """Generate the Hephaestus (Left) ./mind executable with single-GPU flock serialization."""
    mind_cmd = os.environ.get("ROBO_MIND_CMD") or ""
    return f"""#!/usr/bin/env python3
import fcntl, json, os, signal, subprocess, sys
from pathlib import Path

HARNESS = {harness!r}
MODEL = {model!r}
WAKE_TURNS = {int(wake_turns)!r}
MIND_CMD = {mind_cmd!r}
LEFT_ROLE = {LEFT_HEMISPHERE_ROLE!r}

agent_dir = Path(os.environ.get("EMBODY_DIR", {agent_dir_in_box!r}))
live_home = Path(os.environ.get("EMBODY_LIVE") or os.environ.get("SELF_HOME") or str(agent_dir / "home"))
lock_path = agent_dir / ".left_awake"
gpu_lock_path = agent_dir / ".llm_lock"


def active_rung_text() -> str:
    ev_path = live_home / "events.jsonl"
    if not ev_path.exists():
        return "(none declared yet)"
    rungs = {{}}
    for line in ev_path.read_text(encoding="utf-8", errors="replace").splitlines():
        if not line.strip():
            continue
        try:
            ev = json.loads(line)
        except Exception:
            continue
        nm = ev.get("name")
        pl = ev.get("payload") or {{}}
        inm = str(pl.get("name") or "")
        if not inm.startswith("rung/"):
            continue
        if nm == "intent.declared":
            rungs[inm] = pl
        elif nm == "intent.closed":
            rungs.pop(inm, None)
    if not rungs:
        return "(none declared yet)"
    return "\\n\\n".join(
        f"### intent/{{k}} — {{v.get('summary', '')}}\\n{{v.get('description', '')}}"
        for k, v in rungs.items()
    )


def view_text(name: str, skip_marker: str = "") -> str:
    env = dict(os.environ, SELF_HOME=str(live_home))
    try:
        r = subprocess.run(["self", "view", name], capture_output=True, text=True, timeout=8, env=env)
        out = r.stdout.strip()
        if r.returncode == 0 and out and (not skip_marker or skip_marker not in out):
            return out[:2500]
        return ""
    except Exception:
        return ""


def emit_done(rc: int) -> None:
    try:
        lock_path.unlink(missing_ok=True)
    except Exception:
        pass
    env = dict(os.environ, SELF_HOME=str(live_home), SELF_CALLER="left")
    ev = json.dumps({{"name": "left.wake_done", "payload": {{"rc": int(rc)}}}}) + "\\n"
    try:
        subprocess.run(["self", "hear"], input=ev, text=True, capture_output=True, timeout=8, env=env)
    except Exception:
        pass


def main() -> int:
    embody_prompt = sys.stdin.read()
    lock_path.write_text(str(os.getpid()), encoding="utf-8")
    gpu_fd = open(gpu_lock_path, "a+")
    child = None
    rc = 0

    def handle_sig(signum, _frame):
        nonlocal rc
        rc = 128 + signum
        if child is not None and child.poll() is None:
            try:
                child.terminate()
            except Exception:
                pass
        try:
            fcntl.flock(gpu_fd, fcntl.LOCK_UN)
            gpu_fd.close()
        except Exception:
            pass
        emit_done(rc)
        sys.exit(rc)

    signal.signal(signal.SIGTERM, handle_sig)
    signal.signal(signal.SIGINT, handle_sig)

    try:
        # Serialize local LLM calls so Left, Hermes, and Athena never contend on a single GPU
        fcntl.flock(gpu_fd, fcntl.LOCK_EX)
        rview = view_text("right")
        cview = view_text("critic", skip_marker="(no fresh-eyes")
        full_prompt = (
            LEFT_ROLE.strip()
            + "\\n\\n## Active Rung Assigned by Right Hemisphere (Hermes)\\n"
            + active_rung_text()
            + (f"\\n\\n## Fresh-Eyes Code Critic Diagnosis (Athena — `self view critic`)\\n{{cview}}" if cview else "")
            + (f"\\n\\n## Right Hemisphere Audit History (`self view right`)\\n{{rview}}" if rview else "")
            + "\\n\\n---\\n"
            + embody_prompt
        )
        if MIND_CMD:
            child = subprocess.Popen(["/bin/sh", "-c", MIND_CMD], stdin=subprocess.PIPE, text=True)
            child.communicate(full_prompt)
            rc = int(child.returncode or 0)
        elif HARNESS == "opencode":
            cmd = ["opencode", "run", "--standalone", "--auto", "--format", "json", "--model", MODEL, full_prompt]
            child = subprocess.Popen(cmd)
            rc = int(child.wait() or 0)
        elif HARNESS == "claude":
            cmd = ["claude", "-p", "--model", MODEL, "--dangerously-skip-permissions", "--output-format", "stream-json", "--verbose"]
            if WAKE_TURNS > 0:
                cmd.extend(["--max-turns", str(WAKE_TURNS)])
            child = subprocess.Popen(cmd, stdin=subprocess.PIPE, text=True)
            child.communicate(full_prompt)
            rc = int(child.returncode or 0)
        elif HARNESS == "agy":
            cmd = ["agy", "--model", MODEL, "--dangerously-skip-permissions", "--disable-slash-commands", "--output-format", "stream-json", "-p", full_prompt]
            child = subprocess.Popen(cmd)
            rc = int(child.wait() or 0)
        else:
            raise ValueError(f"unsupported harness: {{HARNESS}}")
    finally:
        try:
            fcntl.flock(gpu_fd, fcntl.LOCK_UN)
            gpu_fd.close()
        except Exception:
            pass
        emit_done(rc)
    return rc


if __name__ == "__main__":
    sys.exit(main())
"""


LEJEPA_STEER = """\
## LeJEPA (SIGReg) + LeWorldModel + Tiny Spinal Actor (Exploratory Directive)
- Do NOT fall into the local minimum of hardcoding 20+ brittle raw-joint pose scripts.
- You have `work/lejepa_world.h` + `work/lejepa_py.py` (`liblejepa_world.so` pre-compiled: 4.3 us spinal MLP, 12.6 us surprise, 0.94 ms end-to-end world step, zero numpy/torch needed) and the `lejepa-world-model` lesson in `self`.
- Run an online **LeWorldModel cerebellum** (`# owns: tune`) feeding a **tiny L1-cache spinal actor** (`# after: tune`) over an unbroken `(s, a, s', r)` ring buffer:
  1. Train `z = enc(s)` and `z_hat' = z + pred(z, a)` end-to-end with ONLY two loss terms: `L_pred + lambda * SIGReg([z_t; z_{t+1}])` (zero stop-grad, zero EMA, zero negatives, single knob `lambda=0.05`).
  2. Plan in latent space via multi-step CEM — either reward-free goal matching `plan_goal_cem(s, s_goal)` OR instant Cholesky reward+Fitted-V `fit_value()` + `plan_reward_cem(s)`.
  3. Distill latent imagination (`train_actor`) + multi-step CEM plans (`imitate_step`) into the ~4.3 us spinal actor, hot-swapping atomic weights (`lewm_actor.bin`) into the live reflex with explicit hardware clamps and `# fallback:`.
  4. When climbing rungs, keep `enc`/`pred` and the replay buffer intact — just update rung reward `r(s)` and call `fit_value()` (~2.6 ms)!
  5. Surface `agent.surprise(s, a, sn)` (`surprise_z`) in `state.tune` to catch unmodeled contacts, jams, or anomalies in 12.6 us.
"""

LEJEPA_BOOT_NOTE = (
    " You ALSO have `lejepa-world-model` loaded in `self` plus `work/lejepa_world.h` + `work/lejepa_py.py` "
    "(pre-compiled C99 `liblejepa_world.so`: 4.3 us spinal MLP, 12.6 us surprise, 0.94 ms end-to-end `L_pred + lambda*SIGReg` world step, zero numpy/torch needed): "
    "prefer a tiny online LeWorldModel (`# owns: tune`) + spinal actor (`# after: tune`) with latent CEM planning and calibrated Violation-of-Expectation `surprise_z` over hardcoding brittle raw-joint pose scripts!"
)


def install_lejepa_toolkit(agent_dir: Path, self_bin: str, *, learn_lesson: bool = True) -> None:
    """Copy lejepa_world.h + lejepa_py.py into agent/work, pre-compile liblejepa_world.so, and learn the lesson."""
    work_dir = agent_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    lw_dir = LESSONS_DIR / "lejepa_world"
    for fname in ("lejepa_world.h", "lejepa_py.py"):
        src = lw_dir / fname
        if src.exists():
            (work_dir / fname).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
    lw_hdr = work_dir / "lejepa_world.h"
    lw_so = work_dir / "liblejepa_world.so"
    if lw_hdr.exists():
        subprocess.run(
            ["gcc", "-std=c99", "-O3", "-march=native", "-shared", "-fPIC",
             "-DLEWM_BUILD_SHARED", "-x", "c", str(lw_hdr), "-lm", "-o", str(lw_so)],
            check=True,
            capture_output=True,
        )
    if learn_lesson:
        lp = lw_dir / "lejepa-world-model.json"
        if lp.exists():
            env = dict(os.environ, SELF_HOME=str(agent_dir / "home"), SELF_CALLER="operator")
            subprocess.run(
                [self_bin, "learn", "-"],
                input=lp.read_text(encoding="utf-8"),
                text=True,
                env=env,
                check=True,
                capture_output=True,
            )


def install_pantheon_files(
    agent_dir: Path,
    self_bin: str,
    harness: str,
    model: str,
    wake_turns: int,
    hardware_contract: str,
    steer_text: str = "",
    lessons: bool = True,
    vision: bool = False,
    lejepa: bool = False,
    agent_dir_in_box: str = "/home/agent/work/agent",
) -> None:
    """Install Hephaestus ./mind, pantheon.py, hardware_contract.md, views right/critic, and lessons."""
    work_dir = agent_dir / "work"
    work_dir.mkdir(parents=True, exist_ok=True)
    home = agent_dir / "home"

    # Write executable ./mind and pantheon.py
    mind_p = agent_dir / "mind"
    mind_p.write_text(left_mind_script(harness, model, wake_turns, agent_dir_in_box=agent_dir_in_box), encoding="utf-8")
    os.chmod(mind_p, 0o755)

    pan_p = agent_dir / "pantheon.py"
    pan_p.write_text((PANTHEON_DIR / "pantheon.py").read_text(encoding="utf-8"), encoding="utf-8")
    os.chmod(pan_p, 0o755)

    (agent_dir / "hardware_contract.md").write_text(hardware_contract.strip() + "\n", encoding="utf-8")
    steer_parts = []
    if lejepa:
        steer_parts.append(LEJEPA_STEER.strip())
    if steer_text.strip():
        steer_parts.append(steer_text.strip())
    if steer_parts:
        (agent_dir / "right_steer.md").write_text("\n\n".join(steer_parts) + "\n", encoding="utf-8")

    env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="operator")
    subprocess.run(
        [self_bin, "make", "view", "right", "Right Hemisphere (Hermes) active rung and strategic audit log"],
        input=VIEW_RIGHT_SCRIPT,
        text=True,
        env=env,
        check=True,
        capture_output=True,
    )
    subprocess.run(
        [self_bin, "make", "view", "critic", "Athena fresh-eyes code critic diagnoses on stuck reflexes"],
        input=VIEW_CRITIC_SCRIPT,
        text=True,
        env=env,
        check=True,
        capture_output=True,
    )

    if lessons:
        lps = [LESSONS_DIR / "dual_stack_evo" / "dual-stack-evo-slot.json"]
        if vision:
            lps.append(LESSONS_DIR / "vision" / "visual-cortex-primitives.json")
            for fname in ("embody_vision.h", "sense.h"):
                src = LESSONS_DIR / "vision" / fname
                if src.exists() and not (work_dir / fname).exists():
                    (work_dir / fname).write_text(src.read_text(encoding="utf-8"), encoding="utf-8")
        for lp in lps:
            if lp.exists():
                subprocess.run(
                    [self_bin, "learn", "-"],
                    input=lp.read_text(encoding="utf-8"),
                    text=True,
                    env=env,
                    check=True,
                    capture_output=True,
                )
    if lejepa:
        install_lejepa_toolkit(agent_dir, self_bin, learn_lesson=True)


def pantheon_inner_cmd(
    harness: str,
    right_model: str,
    plateau_wakes: int = 3,
    obs_sock: str = "/run/robot/observe.sock",
    retina_path: str = "/run/robot/retina.bin",
    agent_dir_in_box: str = "/home/agent/work/agent",
    has_steer: bool = False,
    embody_bin: str = "embody",
) -> list[str]:
    """Build the sandbox shell command launching Hermes boot -> Hermes+Athena daemon -> embody run."""
    rmod = shlex.quote(right_model)
    rhar = shlex.quote(harness)
    pw = int(plateau_wakes)
    rcmd_flag = f" --right-cmd {shlex.quote(os.environ['ROBO_RIGHT_CMD'])}" if os.environ.get("ROBO_RIGHT_CMD") else ""
    ccmd_flag = f" --critic-cmd {shlex.quote(os.environ['ROBO_CRITIC_CMD'])}" if os.environ.get("ROBO_CRITIC_CMD") else ""
    steer_flag = f" --steer-file {shlex.quote(agent_dir_in_box + '/right_steer.md')}" if has_steer else ""
    obs_flag = f" --obs-sock {shlex.quote(obs_sock)}" if obs_sock else " --obs-sock ''"
    ret_flag = f" --retina {shlex.quote(retina_path)}" if retina_path else " --retina ''"
    ad = shlex.quote(agent_dir_in_box)
    eb = shlex.quote(embody_bin)
    common = (
        f"python3 ./pantheon.py --agent-dir {ad} --harness {rhar} --model {rmod}"
        f"{obs_flag}{ret_flag} --contract-file {shlex.quote(agent_dir_in_box + '/hardware_contract.md')}"
        f"{rcmd_flag}{ccmd_flag}{steer_flag}"
    )
    return [
        "/bin/sh",
        "-c",
        (
            f"cd {ad} && "
            f"{common} --boot-only >> right.log 2>&1; "
            f"{common} --plateau-wakes {pw} >> right.log 2>&1 & "
            f"{eb} run . >> run.log 2>&1; "
            "exec sleep 2147483647"
        ),
    ]


def count_pantheon_events(events_jsonl: Path) -> dict[str, int]:
    left_wakes = right_audits = critic_diagnoses = macro_windows = 0
    if events_jsonl.exists():
        for ln in events_jsonl.read_text(encoding="utf-8", errors="replace").splitlines():
            if '"embody.woke"' in ln:
                left_wakes += 1
            elif '"right.audit"' in ln and '"via":"hear"' in ln:
                right_audits += 1
            elif '"critic.diagnosis"' in ln:
                critic_diagnoses += 1
            elif '"macro.window"' in ln:
                macro_windows += 1
    return {
        "left_wakes": left_wakes,
        "right_audits": right_audits,
        "critic_diagnoses": critic_diagnoses,
        "macro_windows": macro_windows,
    }
