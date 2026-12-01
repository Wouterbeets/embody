#!/usr/bin/env python3
"""Closed-loop regression & guard-calibration gate for Cart Multi-Link Inverted Pendulum (`saa.myelinate`).

Checks:
  1. Closed-loop swing-up & balance solve count across training seeds 1..6 (no regression vs prev).
  2. Optional `--check-guard`: verifies that the reflex's emitted `predict` guard achieves
     (a) 0 false alarms on nominal seed 1 AND (b) >= 1 prediction violation (`err > tol`)
     on an injected mid-episode cart polarity flip (`u -> -u`), preventing sleepy/toothless guards.
"""
from __future__ import annotations

import argparse
import concurrent.futures
import json
import os
import statistics
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import world

GATE_SEEDS = [1, 2, 3, 4, 5, 6]


def eval_cmd(cmd: str, links: int, regime: str, steps: int, hard_margin: bool = False, plant: str = "ladder") -> dict:
    tasks = [(s, 1.0) for s in GATE_SEEDS]
    if hard_margin:
        tasks.extend([(s, 1.5) for s in range(7, 13)])
    with concurrent.futures.ThreadPoolExecutor(max_workers=min(12, len(tasks))) as ex:
        futs = [ex.submit(world.run_eval, cmd, links, s, steps, regime, None, None, ps, plant) for s, ps in tasks]
        res = [f.result() for f in futs]
    return {
        "solved": sum(1 for r in res if r["solved"]),
        "n": len(res),
        "oobs": sum(1 for r in res if r["oob"]),
        "mean_upright_s": round(statistics.mean(r["upright_s"] for r in res), 3),
        "mean_max_streak_s": round(statistics.mean(r["max_streak_s"] for r in res), 3),
        "mean_score": round(statistics.mean(r["score"] for r in res), 2),
        "p50_us": round(statistics.median(r["ctrl_p50_us"] for r in res), 2),
        "per_seed": res,
    }


def check_guard(cmd: str, links: int, steps: int, plant: str = "ladder") -> dict:
    """Verify 0 false alarms on nominal seed 1 AND >= 1 trigger on injected cart polarity flip."""
    def run_trace(flip_tick: int | None) -> tuple[int, int]:
        w = world.PendulumWorld(links=links, seed=1, steps=steps, regime="nominal", plant=plant)
        proc = subprocess.Popen(
            cmd, shell=True, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, text=True, bufsize=1
        )
        due: dict[int, list[tuple[dict, dict]]] = {}
        emitted = 0
        triggers = 0
        o = w.obs()
        try:
            for i in range(steps):
                for exp, tol in due.pop(i, []):
                    for k, want in exp.items():
                        got = o.get(k)
                        if isinstance(got, (int, float)):
                            t = tol.get(k, tol.get("*", 0.25))
                            if abs(float(got) - float(want)) > float(t):
                                triggers += 1
                                break
                if o["done"]:
                    break
                assert proc.stdin and proc.stdout
                proc.stdin.write(json.dumps(o, separators=(",", ":")) + "\n")
                proc.stdin.flush()
                line = proc.stdout.readline()
                if not line:
                    break
                try:
                    obj = json.loads(line)
                except Exception:
                    obj = {}
                pred = obj.get("predict") if isinstance(obj, dict) else None
                if isinstance(pred, dict) and isinstance(pred.get("expect"), dict) and pred["expect"]:
                    emitted += 1
                    h = max(1, min(500, int(pred.get("horizon") or pred.get("within") or 1)))
                    tol = pred.get("tol") if isinstance(pred.get("tol"), dict) else {}
                    due.setdefault(i + h, []).append((pred["expect"], tol))
                u = world.parse_u(line)
                if flip_tick is not None and i >= flip_tick:
                    u = -u
                o = w.step(u)
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=1.0)
            except Exception:
                proc.kill()
        return emitted, triggers

    em_nom, fa_nom = run_trace(None)
    _, trig_fault = run_trace(500)
    ok = (em_nom > 0) and (fa_nom == 0) and (trig_fault >= 1)
    return {
        "ok": ok,
        "predictions_emitted": em_nom,
        "nominal_false_alarms": fa_nom,
        "fault_triggers": trig_fault,
    }


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("--links", type=int, choices=range(2, 21), default=2)
    p.add_argument("--plant", choices=sorted(world.PLANTS), default="ladder")
    p.add_argument("--regime", choices=["nominal", "shove"], default="nominal")
    p.add_argument("--steps", type=int, default=3000)
    p.add_argument("--min-solved", type=int, default=5)
    p.add_argument("--hard-margin", action="store_true", help="Gate across 12 seeds (1..6 @ 1x + 7..12 @ 1.5x perturbation)")
    p.add_argument("--check-guard", action="store_true", help="Require 0 nominal false alarms AND >=1 fault detection on injected polarity flip")
    a = p.parse_args()

    cand = os.environ.get("SAA_CANDIDATE", "").strip()
    prev = os.environ.get("SAA_PREV", "").strip()
    if not cand:
        sys.stderr.write("gate: SAA_CANDIDATE not set\n")
        return 2

    c = eval_cmd(cand, a.links, a.regime, a.steps, hard_margin=a.hard_margin, plant=a.plant)
    p_res = eval_cmd(prev, a.links, a.regime, a.steps, hard_margin=a.hard_margin, plant=a.plant) if prev and os.path.exists(prev) else None
    total_n = c["n"]
    report: dict = {"candidate": c, "prev": p_res}

    if a.check_guard:
        g = check_guard(cand, a.links, a.steps, plant=a.plant)
        report["guard_calibration"] = g
        if not g["ok"]:
            report["verdict"] = (
                f"REJECT: guard calibration failed (emitted={g['predictions_emitted']}, "
                f"nominal_false_alarms={g['nominal_false_alarms']}, fault_triggers={g['fault_triggers']})"
            )
            print(json.dumps(report, indent=2))
            return 1

    if c["solved"] < a.min_solved:
        report["verdict"] = f"REJECT: solved {c['solved']}/{total_n} < required {a.min_solved}/{total_n}"
        print(json.dumps(report, indent=2))
        return 1
    if p_res is not None:
        if c["solved"] < p_res["solved"]:
            report["verdict"] = f"REJECT: solved regressed {p_res['solved']} -> {c['solved']}"
            print(json.dumps(report, indent=2))
            return 1
        if c["solved"] == p_res["solved"] and c["mean_score"] < p_res["mean_score"] - 30.0:
            report["verdict"] = f"REJECT: mean_score regressed {p_res['mean_score']} -> {c['mean_score']}"
            print(json.dumps(report, indent=2))
            return 1

    report["verdict"] = f"ACCEPT: solved {c['solved']}/{total_n}, upright {c['mean_upright_s']}s, score {c['mean_score']}, p50 {c['p50_us']}us"
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
