#!/usr/bin/env python3
"""Run 3-arm live 500 Hz comparison (llm_only vs evo_only vs dual_stack) on the
hardest full 29-DOF Unitree G1 with real hardware motor noise through embody."""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
EMBODY_BIN = os.environ.get("EMBODY_BIN", str(REPO / "embody"))
SELF_BIN = os.environ.get("SELF_BIN", "/home/wouter/go/bin/self")
OPENCODE_BIN = os.environ.get(
    "OPENCODE_BIN",
    "/home/wouter/.local/share/mise/installs/opencode/latest/node_modules/.bin/opencode",
)
PY = sys.executable

SMOKE_MAPPING = {
    "status": "telemetry.state",
    "rpy": "telemetry.imu.euler",
    "gyro": "telemetry.imu.omega",
    "vel": "telemetry.base.vxyz",
    "com_rel": "telemetry.base.com_offset",
    "q": "telemetry.actuators.pos",
    "dq": "telemetry.actuators.vel",
}


def motor_script(use_evo: bool, allow_wake: bool, mapping: dict | None) -> str:
    arg = json.dumps(mapping) if mapping else ""
    after = "# after: tune\n" if use_evo else ""
    return (
        "#!/bin/sh\n"
        f"{after}"
        "# when: always\n"
        "# want: 1.0\n"
        "# resident: jsonl\n"
        f"exec {PY} {HERE / 'control.py'} motor {'1' if allow_wake else '0'} {shlex_q(arg)}\n"
    )


def tune_script() -> str:
    return (
        "#!/bin/sh\n"
        "# owns: tune\n"
        "# when: always\n"
        "# want: 0.9\n"
        "# resident: jsonl\n"
        f"exec {PY} {HERE / 'control.py'} tune\n"
    )


def shlex_q(s: str) -> str:
    return "'" + s.replace("'", "'\"'\"'") + "'"


def world_wrapper(seed: int, seconds: float, out_file: Path) -> str:
    return f"#!/bin/sh\nexec {PY} {HERE / 'physics.py'} --seed {seed} --seconds {seconds} --out {shlex_q(str(out_file))}\n"


def mind_script(use_evo: bool, live: bool, provider: str, model: str, mind_out: Path) -> str:
    after_hdr = "# after: tune\\n" if use_evo else ""
    return f"""#!/usr/bin/env python3
import json, os, re, shlex, subprocess, sys, time
from pathlib import Path

sys.path.insert(0, {str(HERE)!r})
from control import decode_state

t0 = time.perf_counter()
raw = subprocess.check_output([{EMBODY_BIN!r}, "state", "--raw"], text=True).strip().splitlines()[-1]
pkt = json.loads(raw)

live = {live!r}
provider = {provider!r}
model = {model!r}
cost = 0.0
diagnosis = "smoke decoder"
mapping = {SMOKE_MAPPING!r}

if live:
    prompt = (
        "A 500 Hz 29-DOF Unitree G1 humanoid switched to Firmware v2.0 nested telemetry.\\n"
        "No tools. Return ONLY a JSON object with keys: diagnosis (short string) and mapping (object with exact keys "
        "status, rpy, gyro, vel, com_rel, q, dq mapped to dot-paths from packet root):\\n"
        + json.dumps({{k: v for k, v in pkt.items() if k != "echo"}})[:2800]
    )
    if provider == "bedrock":
        cfg = {{
            "instructions": [],
            "providers": {{"amazon-bedrock": {{"settings": {{"region": "eu-west-3", "profile": "services"}}}}}},
            "policies": [{{"action": "tool.use", "resource": "*", "effect": "deny"}}],
        }}
        env = dict(os.environ, OPENCODE_CONFIG_CONTENT=json.dumps(cfg), SELF_RECALL_SKIP="1")
        cmd = [{OPENCODE_BIN!r}, "run", "--standalone", "--archived", "--format", "json", "--model", model, prompt]
        p = subprocess.run(cmd, stdin=subprocess.DEVNULL, capture_output=True, text=True, env=env, timeout=45, check=True)
        text = ""
        for line in p.stdout.splitlines():
            line = line.strip()
            if not line.startswith("{{"):
                continue
            ev = json.loads(line)
            if ev.get("type") == "text":
                text += ev.get("part", {{}}).get("text", "")
            elif ev.get("type") == "step_finish":
                c = ev.get("part", {{}}).get("cost")
                if isinstance(c, (int, float)):
                    cost += float(c)
    else:
        import urllib.request
        req_body = json.dumps({{
            "model": model,
            "messages": [{{"role": "user", "content": prompt}}],
            "temperature": 0.0,
            "max_tokens": 512,
        }}).encode()
        req = urllib.request.Request(
            os.environ.get("LOCAL_LLM_URL", "http://127.0.0.1:8080/v1/chat/completions"),
            data=req_body,
            headers={{"Content-Type": "application/json"}},
        )
        with urllib.request.urlopen(req, timeout=45) as resp:
            data = json.loads(resp.read().decode())
        text = data["choices"][0]["message"]["content"]

    m = re.search(r"\\{{[\\s\\S]*\\}}", text)
    if not m:
        raise RuntimeError(f"no JSON object in LLM reply: {{text[:240]}}")
    parsed = json.loads(m.group(0))
    diagnosis = str(parsed.get("diagnosis") or "")
    mapping = parsed["mapping"]

# Validate mapping against live packet before hot-swapping!
decode_state(pkt, mapping)

body_dir = Path(os.environ.get("EMBODY_BODY") or (Path(os.environ["EMBODY_DIR"]) / "body"))
body_motor = body_dir / "commands" / "motor"
arg = shlex.quote(json.dumps(mapping))
body_motor.write_text(
    "#!/bin/sh\\n"
    "{after_hdr}"
    "# when: always\\n"
    "# want: 1.0\\n"
    "# resident: jsonl\\n"
    f"exec {PY} {str(HERE / 'control.py')} motor 1 {{arg}}\\n"
)
body_motor.chmod(0o755)
subprocess.run([{EMBODY_BIN!r}, "apply"], check=True)
Path({str(mind_out)!r}).write_text(json.dumps({{
    "tick": pkt.get("t"),
    "diagnosis": diagnosis,
    "mapping": mapping,
    "cost": round(cost, 6),
    "seconds": round(time.perf_counter() - t0, 3),
}}, indent=2) + "\\n")
subprocess.run([{EMBODY_BIN!r}, "sleep", "patched firmware v2.0 telemetry mapping"], check=True)
"""


def run_arm(seed: int, arm: str, seconds: float, live: bool, provider: str, model: str) -> dict:
    with tempfile.TemporaryDirectory(prefix=f"g1hard-{seed}-{arm}-") as td:
        root = Path(td)
        home = root / "home"
        home.mkdir()
        world_out = root / "world.json"
        mind_out = root / "mind.json"

        use_evo = arm in ("evo_only", "dual_stack")
        allow_wake = arm in ("llm_only", "dual_stack")

        world_p = root / "world"
        world_p.write_text(world_wrapper(seed, seconds, world_out))
        world_p.chmod(0o755)

        mind_p = root / "mind"
        mind_p.write_text(mind_script(use_evo, live, provider, model, mind_out))
        mind_p.chmod(0o755)

        limits = {
            "warm_mind": False,
            "mind_per_day": 1,
            "mind_timeout": "45s",
            "per_day": 100000,
            "free": ["origin>=0"],
            "require_bets": True,
        }
        (root / "limits.json").write_text(json.dumps(limits, indent=2) + "\n")
        if arm == "evo_only":
            (root / "off-mind").touch()

        env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="bench", PATH=f"{Path(EMBODY_BIN).parent}:{Path(SELF_BIN).parent}:{os.environ.get('PATH', '')}")

        if use_evo:
            subprocess.run(
                [SELF_BIN, "make", "command", "tune", "Bottom-up 29-DOF motor/IMU evolutionary tuner", "--resident", "jsonl"],
                input=tune_script(), text=True, env=env, check=True, capture_output=True,
            )
        subprocess.run(
            [SELF_BIN, "make", "command", "motor", "29-DOF Unitree G1 balance & squat controller", "--resident", "jsonl"],
            input=motor_script(use_evo, allow_wake, None), text=True, env=env, check=True, capture_output=True,
        )

        r = subprocess.run(
            [EMBODY_BIN, "run", str(root)],
            env=env,
            capture_output=True,
            text=True,
            timeout=max(60, int(seconds * 2.5) + 45),
        )
        if not world_out.exists():
            raise RuntimeError(f"arm {arm} failed (rc={r.returncode}):\n{r.stderr[-800:]}")

        res = json.loads(world_out.read_text())
        res["arm"] = arm
        res["mind"] = json.loads(mind_out.read_text()) if mind_out.exists() else None
        res["wakes"] = 1 if res["mind"] else 0
        return res


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--seeds", type=int, nargs="+", default=[501])
    ap.add_argument("--seconds", type=float, default=60.0)
    ap.add_argument("--arms", nargs="+", default=["llm_only", "evo_only", "dual_stack"])
    ap.add_argument("--live", action="store_true")
    ap.add_argument("--provider", choices=["bedrock", "local"], default="bedrock")
    ap.add_argument("--model", default="amazon-bedrock/eu.anthropic.claude-sonnet-5")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()

    runs = []
    for seed in args.seeds:
        with concurrent.futures.ThreadPoolExecutor(max_workers=len(args.arms)) as ex:
            futs = [ex.submit(run_arm, seed, arm, args.seconds, args.live, args.provider, args.model) for arm in args.arms]
            for fut in futs:
                r = fut.result()
                runs.append(r)
                m = r.get("mind") or {}
                print(
                    f"seed={seed} arm={r['arm']:10s} uptime={r['uptime_pct']:5.2f}% "
                    f"(pre={r['pre_fw_uptime_pct']:5.2f}% post={r['post_fw_uptime_pct']:5.2f}%) "
                    f"falls={r['falls']:2d} tilt={r['mean_upright_tilt_rad']:.3f} "
                    f"heat={r['max_thermal_load']:.2f} lat={r['latency_ms']}ms "
                    f"miss={r['missing']} late={r['late']} repair={r['repair_tick']} cost=${m.get('cost', 0):.4f}",
                    flush=True,
                )

    out_obj = {"live": args.live, "provider": args.provider, "model": args.model, "runs": runs}
    Path(args.out).write_text(json.dumps(out_obj, indent=2) + "\n")


if __name__ == "__main__":
    main()
