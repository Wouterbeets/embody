import hashlib
import json
import os
import shutil
import subprocess
import sys
import time
from pathlib import Path

from cb import Breaker

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
EMBODY = REPO / "embody"
SIM = HERE / "sim.py"
PY = sys.executable
SELF = shutil.which("self") or str(Path.home() / "go/bin/self")
FORMATS = ("A", "B", "C")


def drive(seed, private, decide):
    p = subprocess.Popen([PY, str(SIM), "--seed", str(seed), "--private", str(private)],
                         stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True, bufsize=1)
    lat = []
    for line in p.stdout:
        s = json.loads(line)
        t0 = time.perf_counter_ns()
        impl = decide(s)
        lat.append((time.perf_counter_ns() - t0) / 1000)
        p.stdin.write(json.dumps({"acts": [{"a": "route", "job": s["job"], "impl": impl}]}) + "\n")
        p.stdin.flush()
    p.stdin.close()
    if p.wait() != 0:
        raise RuntimeError(f"sim seed {seed} exited {p.returncode}")
    return lat


def run_python_arm(seed, kind, cb_params, out):
    out.mkdir(parents=True, exist_ok=True)
    private = out / "private.json"
    if kind == "always-fast":
        decide = lambda s: "fast"
        breaker = None
    else:
        breaker = Breaker(**cb_params)

        def decide(s):
            breaker.observe(s)
            return breaker.route(s["format"], s["job"], s["tick"])
    lat = drive(seed, private, decide)
    return {"private": str(private), "step_us": lat, "trips": breaker.trips if breaker else 0,
            "wake_attempts": 0, "mind_invocations": 0}


def fill(path, **subs):
    text = (HERE / "reflexes" / path).read_text()
    for k, v in subs.items():
        text = text.replace(f"@@{k}@@", str(v))
    assert "@@" not in text, (path, text)
    return text


def install(home, name, script, resident=True):
    args = [SELF, "make", "command", name, f"causality ablation {name}"]
    if resident:
        args += ["--resident", "jsonl"]
    subprocess.run(args, input=script, text=True, env=dict(os.environ, SELF_HOME=str(home)),
                   check=True, capture_output=True)


def build_template(dest, variant, cfg, cb_params):
    home = dest / "home"
    scripts = {"receipts": fill("receipts.py")}
    when = ""
    if variant == "cb":
        scripts["breaker"] = fill("breaker.py", BENCH=HERE, CB=json.dumps(cb_params))
        when = " cb_fast"
    scripts["safe"] = fill("safe.py", SAFEWANT=cfg["safe_want"])
    for f in FORMATS:
        scripts[f"fast_{f}"] = fill("fast.py", FMT=f, WHEN=when, WANT=cfg["fast_want"], AT=cfg["at"], MODE=cfg.get("mode", "at"))
    digest = hashlib.sha256(json.dumps(scripts, sort_keys=True).encode()).hexdigest()
    marker = dest / "ready"

    def matches():
        commands = home / "cap" / "command"
        return commands.is_dir() and {d.name for d in commands.iterdir()} == set(scripts) and all(
            (commands / name / "run").is_file() and (commands / name / "run").read_bytes() == script.encode()
            for name, script in scripts.items())

    if marker.is_file() and marker.read_text() == digest and matches():
        return home
    shutil.rmtree(dest, ignore_errors=True)
    home.mkdir(parents=True)
    for name, script in scripts.items():
        install(home, name, script)
    if not matches():
        raise RuntimeError(f"installed reflex mismatch at {home}")
    marker.write_text(digest)
    return home


MIND = """#!/bin/sh
echo "$(date -u +%FT%T.%NZ) mind wake attempted: $*" >> "{log}"
cat > /dev/null
exit 1
"""


def run_embody_arm(seed, policy, template_home, cfg, out):
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    shutil.copytree(template_home, out / "home", symlinks=True)
    private = out / "private.json"
    world = out / "world"
    world.write_text(f"#!/bin/sh\nexec {PY} {SIM} --seed {seed} --private {private}\n")
    world.chmod(0o755)
    mind = out / "mind"
    mind.write_text(MIND.format(log=out / "mind_wakes.log"))
    mind.chmod(0o755)
    (out / "off-mind").write_text("the mind is disconnected for the blind evaluation\n")
    limits = {"surprise": cfg["surprise"], "rearm_after": cfg["rearm_after"], "strikes": cfg["strikes"],
              "hold_margin": 0.1, "stall": 1_000_000, "wait_on_empty": False, "bet_policy": policy}
    (out / "limits.json").write_text(json.dumps(limits, indent=1) + "\n")
    r = subprocess.run([str(EMBODY), "run", str(out), f"--bet-policy={policy}"], capture_output=True, text=True,
                       env=dict(os.environ, SELF_HOME=str(out / "home")), timeout=600)
    if r.returncode != 0:
        raise RuntimeError(f"embody seed {seed} {policy}: {r.stderr[-800:]}")
    lat = []
    with open(out / "runs" / "trace.jsonl") as f:
        for line in f:
            lat.append(json.loads(line)["step_us"])
    ev = body_events(out / "home")
    wakes = (out / "mind_wakes.log").read_text().count("\n") if (out / "mind_wakes.log").exists() else 0
    return {"private": str(private), "step_us": lat, "mind_invocations": wakes, **ev}


def body_events(home):
    counts = {"withdrawn": 0, "rearmed": 0, "held": 0, "unsure": 0, "surprised": 0, "woke": 0, "failed": 0}
    first_withdraw = []
    scored = {}
    with open(home / "events.jsonl") as f:
        for line in f:
            if '"embody.' not in line:
                continue
            ev = json.loads(line)
            name = ev.get("name", "")
            short = name.removeprefix("embody.")
            if short in counts:
                counts[short] += 1
            if short == "withdrawn":
                first_withdraw.append({"reflex": ev["payload"]["reflex"], "step": ev["payload"]["step"]})
            if short == "scored":
                scored[ev["payload"]["reflex"]] = {k: ev["payload"].get(k) for k in ("kept", "missed", "unbet", "wanted", "chosen", "void")}
    return {"events": counts, "withdrawals": first_withdraw, "ledger": scored,
            "wake_attempts": counts["withdrawn"] + counts["held"] + counts["unsure"] + counts["woke"]}
