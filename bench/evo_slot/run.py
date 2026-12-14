import argparse
import json
import os
import subprocess
import tempfile
from pathlib import Path

from agent import HERE, MODEL, setup
from service import SPAN

ARMS = ("llm_only", "evo_only", "dual_stack")


def trial(binary, arm, seed, live):
    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp)
        env = {
            k: v
            for k, v in os.environ.items()
            if not k.startswith(("EMBODY_", "SELF_", "OPENCODE_"))
        }
        env.update(
            BENCH_DIR=tmp,
            SELF_HOME=tmp + "/home",
            ARM=arm,
            SEED=str(seed),
            LIVE=str(int(live)),
            PATH=str(binary.parent) + ":" + env["PATH"],
        )
        setup(root, arm, env)
        result = subprocess.run(
            [binary, "run", root],
            env=env,
            cwd=root,
            check=False,
            capture_output=True,
            text=True,
            timeout=120,
        )
        if result.returncode or not (root / "result").exists():
            raise RuntimeError(
                result.stderr[-1200:]
                + str([f.read_text()[-800:] for f in (root / "runs").glob("*.log")])
            )
        data = json.loads((root / "result").read_text())
        wakes = [json.loads(p.read_text()) for p in sorted(root.glob("done*"))]
        windows = json.loads((root / "windows").read_text())
        events = [
            json.loads(l)["name"]
            for l in (root / "home/events.jsonl").read_text().splitlines()
        ]
        if events.count("embody.slept") != len(wakes) or events.count(
            "embody.woke"
        ) != len(wakes):
            raise RuntimeError(events[-20:])
        if any("error" in w for w in wakes):
            print([w["error"] for w in wakes if "error" in w], flush=True)
        repair = next(
            (w["window"] - 3 * SPAN for w in windows if "west" in w["routes"]), None
        )
        return dict(
            arm=arm,
            seed=seed,
            wakes=wakes,
            tuned=sum(w["applied_version"] > 0 for w in windows),
            repair=repair,
            **data,
        )


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--live", action="store_true")
    parser.add_argument("--seeds", type=int, nargs="+", default=[7])
    parser.add_argument("--arms", choices=ARMS, nargs="+", default=ARMS)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    runs = []
    with tempfile.TemporaryDirectory() as tmp:
        binary = Path(tmp) / "embody"
        subprocess.run(
            ["go", "build", "-o", binary, "."], cwd=HERE.parents[1], check=True
        )
        for seed in args.seeds:
            for arm in args.arms:
                row = trial(binary, arm, seed, args.live)
                runs.append(row)
                print(
                    seed,
                    arm,
                    [round(p["score"], 3) for p in row["phases"]],
                    row["tuned"],
                    [w["t"] for w in row["wakes"]],
                    flush=True,
                )
                args.out.write_text(
                    json.dumps(
                        {"model": MODEL if args.live else "script", "runs": runs},
                        indent=2,
                    )
                    + "\n"
                )


if __name__ == "__main__":
    main()
