#!/usr/bin/env python3
"""Play-by-play status monitor for bench/franka_kitchen live runs."""
from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def main() -> None:
    print(f"franka-kitchen play-by-play {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}\n")
    if not RESULTS.exists():
        print("(no results yet)")
        return
    for d in sorted(RESULTS.iterdir()):
        if not d.is_dir():
            continue
        live_p = d / "world_live.json"
        summ_p = d / "world_summary.json"
        p = summ_p if summ_p.exists() else live_p
        if not p.exists():
            print(f"== {d.name} [starting...]")
            continue
        w = json.loads(p.read_text())
        status = "DONE" if summ_p.exists() else f"{w.get('wall_s', 0)/60:.1f}m"
        print(f"== {d.name} [{status}]")
        print(
            f"   kitchen: ever={w.get('ever_score',0)}/7  best_ep={w.get('best_episode_score',0)}/7  "
            f"now={w.get('current_score',0)}/7  ep={w.get('episodes',1)}  ticks={w.get('ticks',0)}  cmds={w.get('cmd_count',0)}"
        )
        print(f"   done_ever: {w.get('completed_ever', {})}")
        dists = w.get("dists") or {}
        if dists:
            print("   dists: " + "  ".join(f"{k}={v:.2f}" for k, v in dists.items()))
        minds = sorted((d / "work" / "agent" / "runs").glob("*.mind"))
        print(f"   wakes: {len(minds)}")
        if minds:
            tail = minds[-1].read_text(errors="replace").splitlines()
            for line in reversed(tail[-80:]):
                if '"type":"text"' in line:
                    try:
                        txt = json.loads(line).get("part", {}).get("text", "").strip().replace("\n", " ")
                        if txt:
                            print(f"   said:  {txt[:220]}")
                            break
                    except Exception:
                        pass
        print()


if __name__ == "__main__":
    main()
