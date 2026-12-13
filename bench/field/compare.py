#!/usr/bin/env python3
"""Paired adaptation experiment. Pass a freshly built embody binary."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import random
import shlex
import statistics
import subprocess
import sys
import tempfile

PHASE = 400
ARMS = ("off", "cut", "open", "evolve")
REFLEXES = {
    "left": ("left", -0.3, "left_ok", {"l": 1}),
    "back": ("back", 0.3, "back_ok", {"b": 1}),
    "brace": ("right", 0, "right_ok", {"brace": True}),
    "cruise": ("right", 0, "right_ok", {"brace": False}),
}


def world(seed):
    rng = random.Random(seed)
    state = dict(left_ok=0, back_ok=0, right_ok=0)
    history = [(False, False)] * 3
    rows = []
    # Each candidate always follows one source, with one tick of lag.
    # After an action the success counter reveals which action was right.
    losses = [0.0, 0.0]
    for step in range(2 * PHASE):
        # The next observation settles the previous action. One source
        # predicts a shock with variable delay. The other is a distractor.
        cues = (rng.random() < 0.23, rng.random() < 0.23)
        if not step:
            cues = (False, False)
        else:
            state["left_ok"] += int(not cues[0])
            state["back_ok"] += int(not cues[1])
        lag = 1 if rng.random() < 0.8 else 2
        shock = history[-lag][step // PHASE] ^ (rng.random() < 0.03)
        print(json.dumps(state), flush=True)
        acts = json.loads(input())["acts"]
        if len(acts) != 1 or acts[0].keys() != {"l", "b", "brace"}:
            raise RuntimeError(f"incomplete frame at {step}: {acts}")
        brace = acts[0]["brace"]
        state["right_ok"] += int(shock == brace)
        previous = history[-1]
        adaptive = previous[int(losses[1] < losses[0])]
        rows.append([shock, brace, *previous, adaptive])
        for i, prediction in enumerate(previous):
            penalty = (3 if shock else 1) if prediction != shock else 0
            losses[i] = 0.95 * losses[i] + penalty
        history.append(cues)
    Path("decisions.json").write_text(json.dumps(rows))


def install(path):
    for name, (slot, pos, counter, act) in REFLEXES.items():
        reply = json.dumps({"acts": [act]})
        script = f"""#!/bin/sh
# owns: world.{slot}
# when: always
# want: 0.5
# pos: {pos}
# expect: {counter}>@0
while IFS= read -r line; do echo '{reply}'; done
"""
        subprocess.run(["self", "make", "command", name, name, "--resident", "jsonl"],
                       env=dict(os.environ, SELF_HOME=str(path / "home")), input=script,
                       text=True, capture_output=True, check=True)


def trial(binary, seed, arm):
    with tempfile.TemporaryDirectory() as tmp:
        path = Path(tmp)
        install(path)
        field = dict(enabled=arm != "off", cut=arm == "cut", seed=seed, sigma=2,
                     fuzz=0.08, max_want=0.45, max_in=0, max_out=0, learn_rate=0.35,
                     evo_steps=6 if arm == "evolve" else 0, evo_every=8)
        limits = dict(hold_margin=0.02, surprise=10, wait_on_empty=False, field=field)
        (path / "limits.json").write_text(json.dumps(limits))
        (path / "off-mind").touch()
        cmd = shlex.join([sys.executable, str(Path(__file__).resolve()), "--world", str(seed)])
        (path / "world").write_text("#!/bin/sh\nexec " + cmd + "\n")
        (path / "world").chmod(0o755)
        proc = subprocess.run([binary, "run", tmp], capture_output=True, text=True, timeout=60)
        if proc.returncode or not (path / "decisions.json").exists():
            raise RuntimeError(proc.stderr)
        return json.loads((path / "decisions.json").read_text())


def score(rows, col):
    # A missed shock costs three times an unnecessary brace. Record both.
    missed = sum(row[0] and not row[col] for row in rows)
    false = sum(not row[0] and row[col] for row in rows)
    return dict(misses=missed, false_alarms=false, loss=3 * missed + false)


def compare(binary, seeds, first_seed=1):
    seed_range = range(first_seed, first_seed + seeds)
    result = []
    for seed in seed_range:
        for arm in ARMS:
            rows = trial(binary, seed, arm)
            if arm == "off":
                schedule = [(r[0], r[2], r[3]) for r in rows]
            if len(rows) != 2 * PHASE or schedule != [(r[0], r[2], r[3]) for r in rows]:
                raise RuntimeError(f"unpaired schedule for {arm} on seed {seed}")
            for label, col in [(arm, 1)] + ([("previous_left", 2), ("adaptive", 4)] if arm == "off" else []):
                blocks = [score(rows[i:i+100], col) for i in range(0, len(rows), 100)]
                result.append(dict(arm=label, seed=seed, blocks=blocks, **score(rows, col)))
    return result


def summarize(result):
    by_key = {(r["arm"], r["seed"]): r for r in result}
    seeds = sorted({r["seed"] for r in result})
    for label in (*ARMS, "previous_left", "adaptive"):
        group = [r for r in result if r["arm"] == label]
        curve = [round(statistics.mean(b["loss"] for b in block), 1)
                 for block in zip(*(r["blocks"] for r in group))]
        means = {k: round(statistics.mean(r[k] for r in group), 2)
                 for k in ("loss", "misses", "false_alarms")}
        print(label, "means", means, curve)
    for a, b in [("open", "cut"), ("evolve", "open")]:
        delta = [by_key[a, i]["loss"] - by_key[b, i]["loss"] for i in seeds]
        print(f"{a} minus {b}, paired loss {statistics.mean(delta):+.2f}, "
              f"wins {sum(d < 0 for d in delta)}, ties {delta.count(0)}, losses {sum(d > 0 for d in delta)}")
        for metric, measure in [
            ("overall", lambda r: r["loss"]),
            ("equal costs", lambda r: r["misses"] + r["false_alarms"]),
            ("first 100", lambda r: r["blocks"][0]["loss"]),
            ("100 after switch", lambda r: r["blocks"][PHASE // 100]["loss"]),
        ]:
            # The independent unit is a full paired seed, not a tick.
            diffs = [measure(by_key[a, i]) - measure(by_key[b, i]) for i in seeds]
            rng = random.Random(1)
            n = len(seeds)
            samples = sorted(sum(rng.choices(diffs, k=n)) / n for _ in range(10000))
            print(f"  {metric}: {statistics.mean(diffs):+.2f} "
                  f"(95% bootstrap interval {samples[250]:+.2f} to {samples[9749]:+.2f})")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--binary", type=Path, default=Path("./embody"))
    parser.add_argument("--seeds", type=int, default=16)
    parser.add_argument("--first-seed", type=int, default=1)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--report", type=Path, help="summarize an existing result file")
    parser.add_argument("--world", type=int, help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.world is not None:
        world(args.world)
    elif args.report:
        summarize(json.loads(args.report.read_text())["runs"])
    else:
        if args.seeds < 1:
            parser.error("--seeds must be positive")
        results = compare(args.binary.resolve(), args.seeds, args.first_seed)
        summarize(results)
        if args.out:
            args.out.write_text(json.dumps(dict(
                sha256=hashlib.sha256(args.binary.read_bytes()).hexdigest(), runs=results), indent=2) + "\n")
