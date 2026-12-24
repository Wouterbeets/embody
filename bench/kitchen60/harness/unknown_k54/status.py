#!/usr/bin/env python3
"""Read-only live status dashboard for unknown-k54."""
import json
import time
from pathlib import Path

D = Path(__file__).resolve().parent


def read(p: Path):
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}


def main():
    st = read(D / "status.json")
    live = read(D / "world_live.json")
    holds = read(D / "holds.json")
    vs = read(D / "view/status.json")
    gcp = read(D / "private/gcp_spend.json")

    body_py = [p for p in (D / "work").glob("*.py") if p.is_file()]
    loc = sum(len(p.read_text(errors="replace").splitlines()) for p in body_py)
    all_files = [p for p in (D / "work").iterdir() if p.is_file() and not p.name.startswith(".")]

    print(f"unknown-k54 · mode={st.get('mode', 'starting')} · elapsed={st.get('elapsed_s', 0)}s · updated {int(time.time() - st.get('updated', time.time()))}s ago")
    print(f"World: task={live.get('task')} · holds={len(holds)}/8 {list(holds.keys())} · first_true={live.get('score', 0)} · falls={live.get('fall_count', 0)} · invalid={live.get('invalid_ticks', 0)}")
    print(f"Servo: rev={vs.get('revision', 'r000')} · world/servo Hz={vs.get('world_hz', 0):.1f}/{vs.get('servo_hz', 0):.1f} · body={len(all_files)} files / {len(body_py)} .py ({loc} LOC)")

    slots = st.get("slots") or []
    parts = []
    tot_usd = 0.0
    for s in slots:
        tot_usd += s.get("cost_usd", 0.0)
        el = f"{int(time.time() - s['started'])}s" if s.get("status") == "running" and s.get("started") else "-"
        parts.append(f"s{s['slot']}/{s.get('role')}:{s['status']}({el},v{s['visits']})")
    print(f"Opus (rolling 4): {' | '.join(parts)} · completed_usd=${tot_usd:.2f}")
    print(f"GCP Spot Pool: €{gcp.get('spent_eur', 0.0):.3f} / €100.00 · jobs={gcp.get('jobs', 0)}")


if __name__ == "__main__":
    main()
