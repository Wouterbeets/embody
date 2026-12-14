---
name: embody
description: Install `self` and `embody`, learn reusable lessons from embody.beets.cloud, and build, verify, and run dual-stack embodied agents (fast resident reflexes + bottom-up `# owns: tune` adaptation + rare top-down LLM wakes). Use when the user wants to install embody, try an example embodied agent, pull an embody lesson, or turn a service, script, game, or robot into an embodied agent.
---

# Embody — Composable Embodied Agents (`self` + `embody`)

`embody` runs a continuous **body** (sub-millisecond reflexes, `# sense:` perception layers, and `# owns: tune` bottom-up optimizers running at `$0/tick`) while waking an LLM **mind** only on structural surprises, schema breaks, or milestones. `self` is the local-first event-sourced ledger that stores the body's capabilities, facts, intents, and transferable **lessons**.

---

## 1. Install `self` and `embody`

Check if both binaries are already on `PATH` (requires Go 1.24+):

```sh
which self embody || (
  go install github.com/wouterbeets/self@latest &&
  go install github.com/wouterbeets/embody@latest
)
export PATH="$(go env GOPATH)/bin:$PATH"
self --help | head -5
embody --help | head -12
```

Verify a C compiler (`cc`) is present if you plan to pack compiled C99 `# sense:` or SHM reflexes (`embody pack`).

---

## 2. Pull Live Lessons into Any `self` Body

Browse the public catalog of inert, verified `self give` lessons (plain-text lineage records — never auto-executed; your agent reads and refits them to its own body):

```sh
curl -fsS https://embody.beets.cloud/lessons/index.json | python3 -m json.tool | head -40
```

Learn a lesson into a target body (`SELF_HOME` points at the agent's `home/` directory):

```sh
# Dual-stack bottom-up evolutionary tuning (# owns: tune) + warm LLM repair:
SELF_HOME=/path/to/agent/home curl -fsS https://embody.beets.cloud/lessons/dual-stack-evo-slot.json | self learn -

# Zero-dep C99 visual cortex primitives (RetinaShm, Sobel/HOG, optical flow, HSV blobs, dHash novelty):
SELF_HOME=/path/to/agent/home curl -fsS https://embody.beets.cloud/lessons/visual-cortex-primitives.json | self learn -

# Inspect what was deposited:
SELF_HOME=/path/to/agent/home self brief
SELF_HOME=/path/to/agent/home self view log --all | tail -20
```

Available published lessons on `https://embody.beets.cloud/lessons/`:
- `dual-stack-evo-slot` — `# owns: tune` bottom-up adaptation + `# after: tune` consumer clamps + warm structural repair (`+0` kernel LOC)
- `visual-cortex-primitives` — `embody_vision.h` (360 LOC C99) + composable `# sense:` `v1_motion`, `v1_edges`, `v4_blobs`
- `visual-cortex-oot` — raw-pixel compiled C visual cortex + Dijkstra minimap planner
- `jacobs-ladder-zomboid` — reflex-ratcheting vs. sleep-opt A/B from raw pixels

---

## 3. Run the 5-Second Reference Dual-Stack Embodied Agent

If this skill directory includes `scripts/quickstart_demo.py`, run it directly:

```sh
python3 scripts/quickstart_demo.py
```

Otherwise, create and run a complete reference embodied agent in a temporary directory (zero external deps, Python 3.9+):

### Reference Agent Layout
Every embodied agent directory has four pieces:
```
my-agent/
├── world          # executable: prints 1 JSON state line/tick on stdout, reads {"acts":[...]} on stdin
├── mind           # executable: invoked ONLY when woken; inspects state, edits body/, calls apply & sleep
├── limits.json    # safety/rate budgets: mind_per_day, per_day, free, require_bets, wake_every
└── home/          # self ledger (events.jsonl + installed reflexes in cap/command/*)
```

### Minimal Reference Wiring (Dual-Stack Pattern)
1. **Bottom-up tuner (`# owns: tune`, `# resident: jsonl`)** — continuously adapts numeric parameters from echoed outcomes (`applied_version`, `score`) and emits versioned lease frames `{"version": t+1, "expires": t+4, "gain": ...}` at `$0/tick`.
2. **Consumer reflex (`# after: tune`, `# resident: jsonl`, `# fallback: hold`)** — validates lease expiry & finiteness, enforces hard safety clamps locally, falls back to nominal values on bad/stale frames, and raises `"wake_mind": "..."` ONLY on structural faults (e.g., breaking telemetry schema change or dead upstream route).
3. **Mind (`mind`)** — wakes only on that structural fault, reads `embody state --raw`, patches `$EMBODY_DIR/body/commands/motor`, validates with `embody check`, hot-swaps live with `embody apply`, and ends the wake with `embody sleep "<handoff note>"`.

Quick standalone test (creates a complete working dual-stack body in `/tmp/embody-quickstart` and runs 120 ticks with drift + mid-run schema break + live hot-swap):

```sh
python3 - <<'PY'
import json, math, os, subprocess, sys, tempfile
from pathlib import Path

root = Path(tempfile.mkdtemp(prefix="embody-ref-"))
home = root / "home"; home.mkdir()
env = dict(os.environ, SELF_HOME=str(home), SELF_CALLER="quickstart")
py = sys.executable

# 1. World: drifting gain + breaking v2 schema at tick 60 (50 Hz, prints summary to result.json)
(root / "world").write_text(f"""#!{py}
import json, math, os, select, sys, time
err_sum, repaired, v2_ok, last_echo = 0.0, None, 0, {{}}
for t in range(120):
    true_gain = 1.0 + 0.45 * math.sin(t / 18.0)
    obs = ({{"t": t, "v": 1, "target": 1.0, "echo": last_echo}} if t < 60
           else {{"t": t, "v": 2, "nested": {{"goal": 1.0}}, "echo": last_echo}})
    sys.stdout.write(json.dumps(obs) + "\\n"); sys.stdout.flush()
    r, _, _ = select.select([0], [], [], 2.0)
    act = {{}}
    if r:
        line = sys.stdin.readline()
        if line:
            acts = (json.loads(line).get("acts") or [{{}}])
            act = acts[0] if acts else {{}}
    u = float(act.get("u", 0.0))
    if t >= 60 and act.get("v2"):
        v2_ok += 1
        if repaired is None: repaired = t
    out = u * true_gain
    err = abs(1.0 - out)
    err_sum += err
    last_echo = {{"origin": t, "version": act.get("version", 0), "err": round(err, 4), "out": round(out, 4)}}
    time.sleep(0.02)
open({str(root / 'result.json')!r}, "w").write(json.dumps({{
    "ticks": 120, "mean_err": round(err_sum / 120, 4), "repaired_at_tick": repaired, "v2_decoded_ticks": v2_ok
}}, indent=2) + "\\n")
""")
(root / "world").chmod(0o755)

# 2. Mind: wakes ONLY on schema v2 break, inspects live packet, hot-patches motor, sleeps
(root / "mind").write_text(f"""#!{py}
import json, os, subprocess
from pathlib import Path
pkt = json.loads(subprocess.check_output(["embody", "state", "--raw"], text=True).strip())
assert "nested" in pkt and "goal" in pkt["nested"]
m = Path(os.environ["EMBODY_DIR"]) / "body" / "commands" / "motor"
m.write_text('''#!{py}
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
m.chmod(0o755)
subprocess.run(["embody", "check"], check=True)
subprocess.run(["embody", "apply"], check=True)
subprocess.run(["embody", "sleep", "patched nested.goal v2 decoder"], check=True)
""")
(root / "mind").chmod(0o755)

(root / "limits.json").write_text(json.dumps({
    "mind_per_day": 5, "mind_timeout": "30s", "per_day": 100000, "free": ["origin>=0"]
}, indent=2) + "\n")

# 3. Install bottom-up tuner (# owns: tune) + consumer motor (# after: tune)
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
        print(json.dumps(rep), flush=True); continue
    tf = s.get("tune") or {{}}
    ok = isinstance(tf.get("version"), int) and tf.get("expires", -1) >= t and math.isfinite(tf.get("u", 1.0))
    u = max(0.2, min(2.5, float(tf["u"]))) if ok else 1.0
    print(json.dumps({{"want": 1.0, "acts": [{{"origin": t, "u": round(u * s["target"], 4), "version": tf.get("version", 0) if ok else 0, "v2": False}}]}}), flush=True)
"""
subprocess.run(["self", "make", "command", "tune", "Bottom-up gain adapter", "--resident", "jsonl"], input=tune_src, text=True, env=env, check=True)
subprocess.run(["self", "make", "command", "motor", "Clamped consumer with v2 wake alarm", "--resident", "jsonl"], input=motor_src, text=True, env=env, check=True)
subprocess.run(["embody", "run", str(root)], env=env, check=True)
print("RESULT:", (root / "result.json").read_text())
PY
```

---

## 4. Authoring Cheat-Sheet (Hard-Won Invariants)

### Reflex Headers
```python
#!/usr/bin/env python3   # Line-1 shebang is REQUIRED before staging!
# resident: jsonl        # Keep process alive (or `shm` for packed C99)
# sense: always          # Perception layer (runs BEFORE slots; emits JSON fields merged into state)
# owns: tune             # Slot producer (its winning act is merged into state["tune"])
# after: tune            # Runs downstream of slot `tune` on the same tick
# when: status=ok        # Guard: single `=` (NEVER `==`), `!=`, `<`, `<=`, `>`, `>=`, `always`, `never`
# every: 10              # Optional cadence (run every N ticks)
# want: 0.9              # Priority weight (ranked by want × trust; reply `want` overrides header)
# fallback: safe_hold    # Safe reflex to take over on crash or surprise withdrawal
```

### Live Mind Session Loop
Inside a wake (`EMBODY_DIR` / `EMBODY_SOCK` are set automatically):
1. `embody status` — check slots, active reflexes, failure tails, and limits.
2. `embody state --raw` — read one compact JSONL line of live world state.
3. Edit scripts in `$EMBODY_DIR/body/commands/` (never edit `home/` directly).
4. `embody check` — dry-run validate syntax, shebangs, guards (`==` lint), and C builds.
5. `embody replay --last 5` — counterfactually test edits against recent ticks before going live.
6. `embody apply` — hot-swap live without stopping the world (keeps `body/` untouched on refusal).
7. `embody sleep "<handoff note>"` (or `embody sleep --for 5000 --until '<guard>'`) — consolidate and sleep at `$0`.

### Packing Sub-Millisecond C99 Residents
```sh
embody scaffold ctrl --in err,rate --out u
embody smoke ctrl.c --state '{"err":0.1,"rate":0.0}'
embody pack ctrl ctrl.c --resident shm --when status=ok --want 0.9 --output body/commands/ctrl
```
For vision worlds with a 64-byte `RETA` v1 RGB24 framebuffer, pack `# sense: always` residents against `embody_vision.h` (from the `visual-cortex-primitives` lesson).

### Five Pitfalls to Avoid
1. **High-rate `free` guard:** Above ~50 Hz, add `"free": ["origin>=0"]` to `limits.json` (and include `"origin": t` in hot acts) so per-act event persistence never stalls the loop.
2. **Never bet on clock time (`t>@0+250`):** A time-only bet earns 100% keeps while doing zero useful work. Bet on real state progress (`score>@0`, `err<@0-0.05`, etc.).
3. **Never use binary `last_bet.kept` to optimize continuous parameters:** Echo `(applied_version, sample_count, numeric_score)` back from the world/consumer so delayed credit attribution is exact.
4. **Always clamp & lease in the consumer:** Reject expired, wrong-version, or non-finite `# owns: tune` frames locally and fall back to safe nominal parameters.
5. **Senses run before slots:** If a `# sense:` layer needs tunable thresholds from `# owns: tune`, echo the winning tune act back from the world on the next tick.

---

## 5. Building an Embodied Agent for the User's Own Problem

When the user asks to embody a real domain (API/service ops, browser/desktop monitor, MuJoCo robot, game, hardware arm):
1. Write a tiny `world` adapter that emits one clean JSON state line per tick and accepts `{"acts":[...]}` on stdin.
2. Pull the closest matching lesson from `https://embody.beets.cloud/lessons/index.json` into `home/` via `self learn -`.
3. Put continuous numeric control/tuning into a `$0/tick` resident (`# owns: tune` + `# after: tune` with hard clamps & safe fallback).
4. Reserve `wake_mind` strictly for structural faults, novel scenes (`motion.scene_cut=1`), or milestone handoffs.
5. Verify with `embody check`, `embody replay`, and a short live run before handing back to the user.
