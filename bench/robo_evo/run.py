import argparse
import concurrent.futures
import json
import os
import subprocess
import sys
import tempfile
import time
from pathlib import Path

from control import decode

HERE = Path(__file__).resolve().parent
ARMS = ("llm_only", "evo_only", "dual_stack")
MODEL = "amazon-bedrock/eu.anthropic.claude-sonnet-5"
CONFIG = {
    "instructions": [],
    "providers": {
        "amazon-bedrock": {"settings": {"profile": "services", "region": "eu-west-3"}}
    },
    "policies": [{"action": "tool.use", "resource": "*", "effect": "deny"}],
}
SCRIPT = {
    "x y z": "base.pos",
    "vx vy vz": "base.vel",
    "roll pitch yaw": "base.rpy",
    "wx wy wz": "base.gyro",
    "q": "joints.pos",
    "dq": "joints.vel",
    "contact": ["feet.L", "feet.R"],
    "status": "state",
}


def source(arm, adapter=None, learn=False):
    header = (
        "# owns: tune\n" if learn else "# after: tune\n" if arm != "llm_only" else ""
    )
    call = "tune()" if learn else f"motor({arm != 'evo_only'}, {adapter!r})"
    return f"""#!{sys.executable}
# when: always
# resident: jsonl
{header}import sys
sys.path.insert(0,{str(HERE)!r})
from control import motor,tune
{call}
"""


def diagnose(packet, record):
    if os.environ["LIVE"] == "0":
        record["cost"] = 0
        return SCRIPT
    prompt = """500Hz humanoid controller lost its flat joint stream. Diagnose this exact packet and patch input paths. No tools. Only return JSON {"diagnosis":"brief","map":{"x y z":"path.to.positionArray","vx vy vz":"path","roll pitch yaw":"path","wx wy wz":"path","q":"jointAngleArrayPath","dq":"jointVelocityArrayPath","contact":["left.path","right.path"],"status":"path"}}. Use dot paths from packet root. """
    result = subprocess.run(
        [
            "opencode",
            "run",
            "--standalone",
            "--archived",
            "--model",
            MODEL,
            "--format",
            "json",
            prompt + json.dumps(packet),
        ],
        env=dict(os.environ, OPENCODE_CONFIG_CONTENT=json.dumps(CONFIG)),
        stdin=subprocess.DEVNULL,
        capture_output=True,
        text=True,
        timeout=23,
        check=True,
    )
    parts = [m.get("part", m) for m in map(json.loads, result.stdout.splitlines())]
    fees = [p["cost"] for p in parts if "cost" in p]
    record.update(
        cost=sum(fees) if fees else None,
        tokens=[p["tokens"] for p in parts if "tokens" in p],
    )
    text = "".join(p["text"] for p in parts if p.get("type") == "text")
    answer = json.loads(text[text.index("{") : text.rindex("}") + 1])
    record["diagnosis"] = answer["diagnosis"]
    return answer["map"]


def mind():
    sys.stdin.readline()
    start = time.monotonic()
    state = json.loads(subprocess.check_output(["embody", "state", "--raw"]))
    record = {"tick": state["tick"], "packet": state["packet"], "cost": None}
    try:
        adapter = diagnose(state["packet"], record)
        if not decode(state["packet"], adapter):
            raise ValueError("no adapter")
        (Path(os.environ["EMBODY_BODY"]) / "commands/walk").write_text(
            source(os.environ["ARM"], adapter)
        )
        subprocess.run(["embody", "apply"], check=True)
        record["adapter"] = adapter
    except (TypeError, KeyError, ValueError, subprocess.SubprocessError) as exc:
        record["error"] = str(exc)
    record["seconds"] = time.monotonic() - start
    subprocess.run(["embody", "sleep", "processed telemetry incident"], check=True)
    (Path(os.environ["BENCH_DIR"]) / "receipt").write_text(json.dumps(record))


def trial(build, args, seed, arm):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("SELF_", "EMBODY_", "OPENCODE_", "WALK_"))
        }
        env.update(
            BENCH_DIR=tmp,
            SELF_HOME=tmp + "/home",
            PATH=str(build) + ":" + env["PATH"],
            WALK=str(build / "walker"),
            ARM=arm,
            SEED=str(seed),
            LIVE=str(int(args.live)),
            SECONDS_SIM=str(args.seconds),
        )
        for name, target in [("world", "physics.py"), ("mind", "run.py mind")]:
            path = root / name
            path.write_text(f'#!/bin/sh\nexec "{sys.executable}" {HERE}/{target}\n')
            path.chmod(0o755)
        (root / "limits.json").write_text(
            json.dumps(
                {
                    "warm_mind": True,
                    "mind_per_day": 1,
                    "mind_timeout": "30s",
                    "per_day": 100000,
                    "free": ["origin>=0"],
                    "require_bets": True,
                }
            )
        )
        if arm == "evo_only":
            (root / "off-mind").touch()
        for name in ["walk"] if arm == "llm_only" else ["walk", "learn"]:
            subprocess.run(
                ["self", "make", "command", name, name, "--resident", "jsonl"],
                input=source(arm, learn=name == "learn"),
                text=True,
                env=env,
                check=True,
                stdout=subprocess.DEVNULL,
            )
        result = subprocess.run(
            [build / "embody", "run", root],
            check=False,
            cwd=root,
            env=env,
            capture_output=True,
            text=True,
            timeout=args.seconds + 25,
        )
        if result.returncode or not (root / "result").exists():
            raise RuntimeError(
                result.stderr[-1200:]
                + str([p.read_text()[-600:] for p in (root / "runs").glob("*.log")])
            )
        row = json.loads((root / "result").read_text())
        events = [
            json.loads(line)["name"]
            for line in (root / "home/events.jsonl").read_text().splitlines()
        ]
        steps = sorted(
            json.loads(line)["step_us"]
            for line in (root / "runs/trace.jsonl").read_text().splitlines()[1:]
        )
        row.update(
            step_us=[steps[int(len(steps) * p)] for p in (0.95, 0.99)],
            arm=arm,
            wakes=events.count("embody.woke"),
            sleeps=events.count("embody.slept"),
            mind=json.loads((root / "receipt").read_text())
            if (root / "receipt").exists()
            else None,
        )
        print(
            seed,
            arm,
            {
                k: v
                for k, v in row.items()
                if k not in ("windows", "schedule", "faults", "mind")
            },
            row["mind"] and row["mind"].get("cost"),
            flush=True,
        )
        return row


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--seconds", type=int, default=60)
    parser.add_argument("--seeds", type=int, nargs="+", default=[7])
    parser.add_argument("--arms", choices=ARMS, nargs="+", default=ARMS)
    parser.add_argument("--live", action="store_true")
    args = parser.parse_args()
    rows = []
    with (
        tempfile.TemporaryDirectory() as tmp,
        concurrent.futures.ThreadPoolExecutor(3) as pool,
    ):
        build = Path(tmp)
        subprocess.run(
            ["go", "build", "-o", build / "embody", "."],
            cwd=HERE.parents[1],
            check=True,
        )
        subprocess.run(
            [
                "cc",
                "-O2",
                HERE.parent / "robo/baselines/ref_walk.c",
                "-lm",
                "-o",
                build / "walker",
            ],
            check=True,
        )
        for seed in args.seeds:
            rows.extend(
                pool.map(
                    lambda arm, seed=seed: trial(build, args, seed, arm), args.arms
                )
            )
            args.out.write_text(
                json.dumps(
                    {"model": MODEL if args.live else "script", "runs": rows}, indent=2
                )
                + "\n"
            )


if __name__ == "__main__":
    mind() if sys.argv[1:] == ["mind"] else main()
