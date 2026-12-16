#!/usr/bin/env python3
"""Concise live play-by-play monitor for RoboCasa + Unitree G1 embody runs."""
from __future__ import annotations

import json
import sys
from datetime import datetime, timezone
from pathlib import Path

HERE = Path(__file__).resolve().parent
RES = HERE / "results"


def latest_run() -> Path | None:
    if not RES.exists():
        return None
    dirs = sorted(p for p in RES.iterdir() if p.is_dir())
    return dirs[-1] if dirs else None


def show_run(d: Path) -> None:
    live_p = d / "world_live.json"
    sum_p = d / "world_summary.json"
    info = {}
    if sum_p.exists():
        info = json.loads(sum_p.read_text())
        state_tag = "FINISHED"
    elif live_p.exists():
        info = json.loads(live_p.read_text())
        state_tag = "LIVE"
    else:
        state_tag = "STARTING"

    wall_m = float(info.get("wall_s", 0.0)) / 60.0
    print(f"== {d.name} [{state_tag} {wall_m:.1f}m]")
    if info:
        print(
            f"   task={info.get('task')} ({info.get('task_idx',0)+1}/{info.get('total_tasks',8)}) "
            f"score={info.get('score',0)}/{info.get('total_tasks',8)}  "
            f"ep={info.get('ep',0)}  ticks={info.get('ticks',0)} ({info.get('actual_hz',0)} Hz)  "
            f"cmds={info.get('cmds',0)}  falls={info.get('fall_count',0)}  "
            f"max_z={info.get('max_pelvis_z',0):.3f}m  max_up={info.get('max_upright_s',0)}s"
        )
        if info.get("lang"):
            print(f"   lang: {info['lang']}")
        if info.get("body"):
            b = info["body"]
            print(
                f"   body: z={b.get('pelvis_z',0):.3f}m  upright={b.get('upright',0):.3f}  "
                f"fallen={b.get('fallen')}  foot_fn={b.get('foot_fn')}"
            )
        if info.get("tasks_done"):
            print(f"   done: {info['tasks_done']}")

    llm_p = d / "llm" / "llm_calls.jsonl"
    if llm_p.exists():
        calls = [json.loads(l) for l in llm_p.read_text().splitlines() if l.strip()]
        spend = sum(float(c.get("cost_usd", 0.0)) for c in calls)
        in_tok = sum(int(c.get("input_tokens", 0)) for c in calls)
        out_tok = sum(int(c.get("output_tokens", 0)) for c in calls)
        print(f"   llm: wakes={len(calls)}  spend=${spend:.4f}  in={in_tok:,}  out={out_tok:,}")

    proxy_p = d / "bedrock_proxy.jsonl"
    if proxy_p.exists():
        lines = [json.loads(l) for l in proxy_p.read_text().splitlines() if l.strip()]
        allows = sum(1 for x in lines if x.get("decision") == "allow")
        denies = sum(1 for x in lines if x.get("decision") == "deny")
        hosts = sorted({x.get("target", "") for x in lines if x.get("decision") == "allow"})
        print(f"   net: bwrap --unshare-net  proxy allow={allows} {hosts}  deny={denies}")

    # Last mind wake output
    minds = sorted((d / "work" / "agent" / "runs").glob("*.mind"))
    if minds:
        print(f"   wakes: {len(minds)} (latest={minds[-1].name})")
        tail = minds[-1].read_text(errors="replace").splitlines()
        for line in reversed(tail[-100:]):
            if '"type":"text"' in line:
                try:
                    txt = json.loads(line).get("part", {}).get("text", "").strip().replace("\n", " ")
                    if txt:
                        print(f"   said:  {txt[:220]}")
                        break
                except Exception:
                    pass


def main() -> None:
    print(f"robocasa-g1 play-by-play {datetime.now(timezone.utc).strftime('%H:%M:%S UTC')}\n")
    if len(sys.argv) > 1:
        show_run(Path(sys.argv[1]))
    else:
        d = latest_run()
        if not d:
            print("no runs yet")
            return
        show_run(d)


if __name__ == "__main__":
    main()
