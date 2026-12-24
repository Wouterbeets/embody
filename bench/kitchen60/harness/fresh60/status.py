#!/usr/bin/env python3
"""Read-only live status dashboard for fresh60."""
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

    ledger = []
    lp = D / "ledger.jsonl"
    if lp.is_file():
        ledger = [json.loads(l) for l in lp.read_text(encoding="utf-8").splitlines() if l.strip()]

    visits = []
    vp = D / "private/opus_visits.jsonl"
    if vp.is_file():
        visits = [json.loads(l) for l in vp.read_text(encoding="utf-8").splitlines() if l.strip()]

    # Body footprint
    body_py = [p for p in (D / "work").glob("*.py") if p.is_file()]
    loc = sum(len(p.read_text(errors="replace").splitlines()) for p in body_py)
    all_files = [p for p in (D / "work").iterdir() if p.is_file() and not p.name.startswith(".")]

    cur = st.get("current") or {}
    print(f"fresh60 · mode={st.get('mode', 'unknown')} · updated {int(time.time() - st.get('updated', time.time()))}s ago")
    print(f"Kitchens settled: {len(ledger)}/60 · 8/8 clears: {sum(r['held']==8 for r in ledger)} (unassisted: {sum(r.get('unassisted_held')==8 for r in ledger)}) · total holds: {sum(r['held'] for r in ledger)}")
    if cur:
        print(f"Now: K{cur.get('n', 0):02d} (layout={cur.get('layout')}, style={cur.get('style')}, lane={cur.get('lane')}) · waves={st.get('waves', 0)} · elapsed={st.get('elapsed_s', 0)}s")
    print(f"World: task={live.get('task')} · holds={len(holds)}/8 {list(holds.keys())} · first_true={live.get('score', 0)} · falls={live.get('fall_count', 0)} · invalid={live.get('invalid_ticks', 0)}")
    print(f"Servo: rev={vs.get('revision', 'r000')} · world/servo Hz={vs.get('world_hz', 0):.1f}/{vs.get('servo_hz', 0):.1f} · body={len(all_files)} files / {len(body_py)} .py ({loc} LOC)")

    slots = st.get("slots") or []
    sline = " | ".join(f"s{s['slot']}:{s.get('role') or '-'}:{s['status']}({s['visits']})" for s in slots)
    tot_usd = sum(v.get("cost_usd", 0.0) for v in visits)
    print(f"Opus (4 parallel): {sline} · total visits={len(visits)} · nominal=${tot_usd:.2f}")
    print(f"GCP Spot Pool: €{gcp.get('spent_eur', 0.0):.3f} / €100.00 · vCPU-hrs={gcp.get('vm_hours', 0.0):.2f} · jobs={gcp.get('jobs', 0)}")

    if ledger:
        print("\nRecent settled kitchens:")
        for r in ledger[-8:]:
            print(f"  K{r['kitchen']:02d} ({r['lane']:9s}): held={r['held']}/8 (unassisted={r.get('unassisted_held')}) falls={r['falls']} invalid={r['invalid']} waves={r['waves']} {r['elapsed_s']}s [{r['reason']}]")


if __name__ == "__main__":
    main()
