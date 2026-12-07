#!/usr/bin/env python3
"""Live head-to-head play-by-play monitor for Unitree G1 (fresh vs metis) runs."""
from __future__ import annotations

import sys
import time
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RESULTS = HERE / "results"
sys.path.insert(0, str(HERE.parent / "robo"))
import status as robo_status  # noqa: E402


def main() -> int:
    since = time.time() - float(sys.argv[1] if len(sys.argv) > 1 else 86400) - 120
    match = sys.argv[2:]
    now = datetime.now(timezone.utc)
    print(f"unitree-g1 play-by-play {now:%H:%M:%S} UTC")
    if not RESULTS.exists():
        print("  (no runs yet)")
        return 0
    for d in sorted(RESULTS.glob("*-g1-*m-*")):
        if not d.is_dir() or not (d / "prompt.txt").exists() or (d / "prompt.txt").stat().st_mtime < since:
            continue
        if match and not any(m in d.name for m in match):
            continue
        name = d.name
        stamp = datetime.strptime(name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        dur_min = float(name.split("-g1-")[1].split("m")[0])
        el = (now - stamp).total_seconds() / 60.0
        finished = (d / "results.json").exists()
        state = "FINISHED" if finished else f"{min(el, dur_min):.1f}/{dur_min:.0f} min"
        a = robo_status.agent_view(d)
        w = robo_status.live(d)
        print(f"\n== {name[17:]} [{state}]")
        if w:
            done_s = ",".join(s["stage"] for s in (w.get("stages_done") or [])) or "none"
            com = w.get("com_now") or [0, 0, 0]
            sprint_s = (
                f" | sprint {w.get('sprint_state')} runs={len(w.get('sprint_runs') or [])} best={w.get('best_sprint_s')}s"
                if w.get("stage") == "sprint" or w.get("sprint_runs")
                else ""
            )
            print(
                f"   g1:    stage={w.get('stage')} (done: {done_s})  com=({com[0]:.2f},{com[1]:.2f},{com[2]:.2f})m  "
                f"up_z={w.get('up_z_now')}  upright={w.get('upright_now')}  cd={w.get('cooldown_s')}s"
            )
            print(
                f"   peaks: max_z={w.get('max_com_z')}m  hold={w.get('max_stand_hold_s')}s  max_x={w.get('max_x')}m  "
                f"uptime={w.get('uptime_pct')}%  falls={w.get('falls')}  rec={w.get('recoveries')}  "
                f"wear={w.get('wear_pct')}%  fresh={w.get('fresh_cmd_pct')}%{sprint_s}"
            )
        else:
            print("   g1:    waiting for first live snapshot...")
        wake_s = f" (wakes={a['wakes']})" if a["wakes"] else ""
        print(f"   mind:  {'ended' if a['done'] else ('cut off' if finished else 'running')}{wake_s}, {a['tools']} tool calls; llm {a['llm_calls']} calls ${a['cost']}")
        print(f"   {robo_status.embody_view(d)}")
        ws = d / "work" / "agent" / "work"
        files = sorted(p.name for p in ws.iterdir()) if ws.is_dir() else []
        print(f"   work/: {' '.join(files)[:160]}")
        if a["last"]:
            print(f"   said:  {a['last'][:280].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
