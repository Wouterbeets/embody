import json
import os
import subprocess
import sys
import time
from pathlib import Path

from control import BASE, PRIMARY

HERE = Path(__file__).resolve().parent
MODEL = "amazon-bedrock/eu.anthropic.claude-sonnet-5"
CONFIG = {
    "instructions": [],
    "providers": {
        "amazon-bedrock": {"settings": {"profile": "services", "region": "eu-west-3"}}
    },
    "policies": [{"action": "tool.use", "resource": "*", "effect": "deny"}],
}


def script(evo, enabled, policy):
    after = "# after: tune\n" if evo else ""
    return f"""#!/usr/bin/env python3
# when: always
# resident: jsonl
{after}import sys
sys.path.insert(0, {str(HERE)!r})
from control import motor
motor({enabled}, {policy!r})
"""


def setup(root, arm, env):
    evo = arm != "llm_only"
    enabled = arm != "evo_only"
    policy = {"from": 0, "caps": BASE, "routes": PRIMARY}
    (root / "policy").write_text(json.dumps(policy))
    for name, file in [("world", "service"), ("mind", "agent")]:
        path = root / name
        path.write_text(f'#!/bin/sh\nexec python3 "{HERE}/{file}.py"\n')
        path.chmod(0o755)
    (root / "limits.json").write_text(
        json.dumps(
            {
                "warm_mind": True,
                "mind_per_day": 3,
                "mind_timeout": "100s",
                "per_day": 1000,
                "require_bets": True,
            }
        )
    )
    if not enabled:
        (root / "off-mind").touch()
    commands = {"dispatch": script(evo, enabled, policy)}
    if evo:
        commands["learn"] = f"""#!/usr/bin/env python3
# when: always
# resident: jsonl
# owns: tune
import sys
sys.path.insert(0, {str(HERE)!r})
from control import tune
tune()
"""
    for name, src in commands.items():
        subprocess.run(
            ["self", "make", "command", name, name, "--resident", "jsonl"],
            input=src,
            text=True,
            env=env,
            check=True,
            stdout=subprocess.DEVNULL,
        )


def decide(e, evo, live, record):
    if not live:
        return {
            "routes": [
                "west" if p["errors"] else r for r, p in zip(e["routes"], e["pools"])
            ],
            "caps": e["caps"],
        }
    prompt = """Service incident. No tools. Return ONLY JSON {"routes":["east","east","east"],"caps":[5,5,5],"diagnosis":"short"} with your revised choices.
Maximize in-deadline successes/offered across three FIFO pools. Each pool has independent east and west upstreams (west standby); errors are upstream failures, rejects mean full queue. Shared CPU contention can cause throughput collapse at excessive concurrency. Each cap integer 2..10. Inspect this delayed sample and repair the route graph or retune as needed. """
    prompt += "Standby is gated: only change routes for pools reporting upstream errors. CPU contention spans both regions. Be concise."
    if evo:
        prompt += "A resident optimizer owns caps; your caps only apply on fallback. "
    env = dict(os.environ, OPENCODE_CONFIG_CONTENT=json.dumps(CONFIG))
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
            prompt + json.dumps(e),
        ],
        env=env,
        stdin=subprocess.DEVNULL,
        check=True,
        capture_output=True,
        text=True,
        timeout=25,
    )
    events = [json.loads(line) for line in result.stdout.splitlines()]
    parts = [m.get("part", m) for m in events]
    fees = [p["cost"] for p in parts if "cost" in p]
    record.update(
        cost=sum(fees) if fees else None,
        tokens=[p["tokens"] for p in parts if "tokens" in p],
    )
    text = "".join(p["text"] for p in parts if p.get("type") == "text")
    if not text:
        raise RuntimeError((result.stderr + result.stdout)[-700:])
    return json.loads(text[text.index("{") : text.rindex("}") + 1])


def mind():
    sys.stdin.readline()
    root = Path(os.environ["BENCH_DIR"])
    evo = os.environ["ARM"] == "dual_stack"
    state = json.loads(subprocess.check_output(["embody", "state", "--raw"]))
    n = state["wakes"] + 1
    record = {"t": state["t"], "echo": state["echo"], "cost": 0}
    start = time.monotonic()
    try:
        decision = decide(state["echo"], evo, os.environ["LIVE"] == "1", record)
        routes, caps = decision["routes"], decision["caps"]
        if not (
            len(routes) == len(caps) == 3
            and all(r in ("east", "west") for r in routes)
            and all(type(c) is int and 2 <= c <= 10 for c in caps)
        ):
            raise ValueError(decision)
        old = json.loads((root / "policy").read_text())
        old.pop("previous", None)
        routes = [
            r if p["errors"] else prev
            for r, p, prev in zip(routes, state["echo"]["pools"], old["routes"])
        ]
        policy = {
            "from": state["t"] + 6,
            "previous": old,
            "caps": caps,
            "routes": routes,
        }
        (Path(os.environ["EMBODY_BODY"]) / "commands/dispatch").write_text(
            script(evo, True, policy)
        )
        subprocess.run(["embody", "apply"], check=True)
        (root / "policy").write_text(json.dumps(policy))
        record.update(decision=decision, installed_routes=routes)
    except (
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        subprocess.SubprocessError,
    ) as error:
        record.update(error=str(error))
        if not record.get("tokens"):
            record["cost"] = None
    record.update(seconds=time.monotonic() - start)
    subprocess.run(["embody", "sleep", "incident processed"], check=True)
    (root / "receipt").write_text(json.dumps(record))
    (root / "receipt").replace(root / f"done{n}")


if __name__ == "__main__":
    mind()
