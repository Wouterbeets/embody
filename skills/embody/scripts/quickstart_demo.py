#!/usr/bin/env python3
"""Self-contained 5-second reference dual-stack embodied agent for `self` + `embody`.

Demonstrates:
  - A drifting noisy world with a breaking telemetry schema change (v1 -> v2) at tick 60.
  - A bottom-up `# owns: tune` resident adapting gain continuously at $0/tick.
  - A `# after: tune` consumer enforcing lease TTL + safety clamps + structural `wake_mind`.
  - A single top-down `mind` wake that inspects `embody state --raw`, patches `motor`,
    runs `embody check` + `embody apply`, and calls `embody sleep` without stopping the world.
"""
from __future__ import annotations

import json
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


def require_bin(name: str) -> str:
    p = shutil.which(name)
    if p:
        return p
    go_bin = Path.home() / "go" / "bin" / name
    if go_bin.exists():
        return str(go_bin)
    repo_bin = Path(__file__).resolve().parents[3] / name
    if repo_bin.exists():
        return str(repo_bin)
    raise SystemExit(f"missing {name!r}; install with: go install github.com/wouterbeets/{name}@latest")


def main() -> None:
    self_bin = require_bin("self")
    embody_bin = require_bin("embody")
    py = sys.executable

    with tempfile.TemporaryDirectory(prefix="embody-quickstart-") as td:
        root = Path(td)
        home = root / "home"
        home.mkdir()
        res_path = root / "result.json"
        env = dict(
            os.environ,
            SELF_HOME=str(home),
            SELF_CALLER="quickstart",
            PATH=f"{Path(embody_bin).parent}:{Path(self_bin).parent}:{os.environ.get('PATH', '')}",
        )

        # 1. World: drifting gain + breaking nested schema at tick 60
        (root / "world").write_text(
            f"""#!{py}
import json, math, select, sys, time
err_v1, err_v2, repaired, v2_ok, last_echo = [], [], None, 0, {{}}
for t in range(120):
    true_gain = 1.0 + 0.45 * math.sin(t / 18.0)
    obs = ({{"t": t, "v": 1, "target": 1.0, "echo": last_echo}} if t < 60
           else {{"t": t, "v": 2, "nested": {{"goal": 1.0}}, "echo": last_echo}})
    sys.stdout.write(json.dumps(obs) + "\\n")
    sys.stdout.flush()
    r, _, _ = select.select([0], [], [], 2.0)
    act = {{}}
    if r:
        line = sys.stdin.readline()
        if line:
            acts = json.loads(line).get("acts") or [{{}}]
            act = acts[0] if acts else {{}}
    u = float(act.get("u", 0.0))
    if t >= 60 and act.get("v2"):
        v2_ok += 1
        if repaired is None:
            repaired = t
    out = u * true_gain
    err = abs(1.0 - out)
    (err_v1 if t < 60 else err_v2).append(err)
    last_echo = {{"origin": t, "version": act.get("version", 0), "err": round(err, 4), "out": round(out, 4)}}
    time.sleep(0.02)
open({str(res_path)!r}, "w").write(json.dumps({{
    "ticks": 120,
    "mean_err_v1": round(sum(err_v1) / len(err_v1), 4),
    "mean_err_v2": round(sum(err_v2) / len(err_v2), 4),
    "repaired_at_tick": repaired,
    "v2_decoded_ticks": v2_ok,
}}, indent=2) + "\\n")
"""
        )
        (root / "world").chmod(0o755)

        # 2. Mind: wakes once on schema v2 break, patches motor live, checks, applies, sleeps
        (root / "mind").write_text(
            f"""#!{py}
import json, os, subprocess
from pathlib import Path

raw = subprocess.check_output(["embody", "state", "--raw"], text=True).strip()
pkt = json.loads(raw)
assert "nested" in pkt and "goal" in pkt["nested"], f"unexpected packet: {{pkt}}"

motor_p = Path(os.environ["EMBODY_DIR"]) / "body" / "commands" / "motor"
motor_p.write_text('''#!{py}
# after: tune
# when: always
# want: 1.0
# resident: jsonl
import json, math, sys
for line in sys.stdin:
    s = json.loads(line); t = s["t"]
    goal = s["target"] if "target" in s else s["nested"]["goal"]
    tf = s.get("tune") or {{}}
    ok = isinstance(tf.get("version"), int) and tf.get("expires", -1) >= t and math.isfinite(tf.get("u", 1.0))
    u = max(0.2, min(2.5, float(tf["u"]))) if ok else 1.0
    print(json.dumps({{"want": 1.0, "acts": [{{"origin": t, "u": round(u * goal, 4), "version": tf.get("version", 0) if ok else 0, "v2": "nested" in s}}]}}), flush=True)
''')
motor_p.chmod(0o755)
subprocess.run(["embody", "check"], check=True)
subprocess.run(["embody", "apply"], check=True)
subprocess.run(["embody", "sleep", "hot-patched nested.goal v2 decoder"], check=True)
"""
        )
        (root / "mind").chmod(0o755)

        (root / "limits.json").write_text(
            json.dumps({"mind_per_day": 5, "mind_timeout": "30s", "per_day": 100000, "free": ["origin>=0"]}, indent=2) + "\n"
        )

        # 3. Install `# owns: tune` resident + `# after: tune` consumer
        tune_src = f"""#!{py}
# owns: tune
# when: always
# want: 0.9
# resident: jsonl
import json, sys
u = 1.0
for line in sys.stdin:
    s = json.loads(line); t = s["t"]; e = s.get("echo") or {{}}
    if e.get("version") and e.get("out", 0) > 0.05:
        u = max(0.3, min(2.2, u * (1.0 + 0.35 * (1.0 - e["out"]))))
    print(json.dumps({{"want": 0.9, "acts": [{{"version": t + 1, "expires": t + 4, "u": round(u, 4)}}]}}), flush=True)
"""
        motor_src = f"""#!{py}
# after: tune
# when: always
# want: 1.0
# resident: jsonl
import json, math, sys
woke = False
for line in sys.stdin:
    s = json.loads(line); t = s["t"]
    if "target" not in s:
        rep = {{"want": 1.0, "acts": [{{"origin": t, "u": 0.0, "version": 0, "v2": False}}]}}
        if not woke:
            woke = True
            rep["wake_mind"] = "Schema v2 broke top-level target; inspect state --raw and patch motor"
        print(json.dumps(rep), flush=True)
        continue
    tf = s.get("tune") or {{}}
    ok = isinstance(tf.get("version"), int) and tf.get("expires", -1) >= t and math.isfinite(tf.get("u", 1.0))
    u = max(0.2, min(2.5, float(tf["u"]))) if ok else 1.0
    print(json.dumps({{"want": 1.0, "acts": [{{"origin": t, "u": round(u * s["target"], 4), "version": tf.get("version", 0) if ok else 0, "v2": False}}]}}), flush=True)
"""
        subprocess.run(
            [self_bin, "make", "command", "tune", "Bottom-up gain adapter", "--resident", "jsonl"],
            input=tune_src, text=True, env=env, check=True, capture_output=True,
        )
        subprocess.run(
            [self_bin, "make", "command", "motor", "Clamped consumer with v2 wake alarm", "--resident", "jsonl"],
            input=motor_src, text=True, env=env, check=True, capture_output=True,
        )

        subprocess.run([embody_bin, "run", str(root)], env=env, check=True)
        res = json.loads(res_path.read_text())
        events = [json.loads(l)["name"] for l in (home / "events.jsonl").read_text().splitlines()]
        res["wakes"] = events.count("embody.woke")
        res["sleeps"] = events.count("embody.slept")
        print(json.dumps(res, indent=2))
        assert res["repaired_at_tick"] is not None and res["v2_decoded_ticks"] >= 50, res
        assert res["mean_err_v1"] < 0.15 and res["mean_err_v2"] < 0.18, res


if __name__ == "__main__":
    main()
