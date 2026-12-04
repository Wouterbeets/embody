#!/usr/bin/env python3
"""Play-by-play for robo runs that are live or finished in the last hour."""
from __future__ import annotations

import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

RESULTS = Path(__file__).resolve().parent / "results"


def _parse_stream(paths: list[Path]) -> tuple[int, list[str], str | None]:
    n_tools, texts, done = 0, [], None
    for p in paths:
        if not p.exists():
            continue
        done = None
        seen_agy_tools: set[int] = set()
        agy_buf: dict[int, list[str]] = {}
        for line in p.open(errors="replace"):
            try:
                o = json.loads(line)
            except ValueError:
                continue
            # Claude stream-json
            if o.get("type") == "assistant":
                for c in (o.get("message") or {}).get("content") or []:
                    if c.get("type") == "tool_use":
                        n_tools += 1
                    elif c.get("type") == "text" and c["text"].strip():
                        texts.append(c["text"].strip())
            elif o.get("type") == "result":
                done = o.get("result", "")
            # agy stream-json
            elif o.get("event") == "step_update":
                su = o.get("step_update") or {}
                idx = su.get("step_index")
                st = su.get("step_type", "")
                if st not in ("", "user_input", "agent_response", "thought") and idx is not None and idx not in seen_agy_tools:
                    seen_agy_tools.add(idx)
                    n_tools += 1
                if st == "agent_response" and isinstance(su.get("text_delta"), str):
                    agy_buf.setdefault(idx, []).append(su["text_delta"])
                    if su.get("state") == "DONE":
                        txt = "".join(agy_buf.pop(idx, [])).strip()
                        if txt:
                            texts.append(txt)
            elif o.get("event") == "result":
                r = o.get("result") or {}
                if isinstance(r.get("response"), str):
                    done = r["response"]
            # opencode --format json
            elif o.get("type") == "tool_use":
                n_tools += 1
            elif o.get("type") == "text":
                t = ((o.get("part") or {}).get("text") or "").strip()
                if t:
                    texts.append(t)
            elif o.get("type") == "step_finish":
                part = o.get("part") or {}
                if part.get("reason") == "stop" and texts:
                    done = texts[-1]
        for chunks in agy_buf.values():
            txt = "".join(chunks).strip()
            if txt:
                texts.append(txt)
    return n_tools, texts, done


def agent_view(d: Path) -> dict:
    mind_logs = sorted((d / "work" / "agent" / "runs").glob("*.mind")) if (d / "work" / "agent" / "runs").is_dir() else []
    paths = mind_logs if mind_logs else [d / "agent.log"]
    n_tools, texts, done = _parse_stream(paths)
    calls = []
    llm = d / "llm" / "llm_calls.jsonl"
    if llm.exists():
        calls = [json.loads(l) for l in llm.read_text().splitlines() if l.strip()]
    return {
        "tools": n_tools, "last": (done or (texts[-1] if texts else "")), "done": done is not None,
        "wakes": len(mind_logs), "llm_calls": len(calls),
        "cost": round(sum(c.get("cost_usd", 0) for c in calls), 2),
    }


def live(d: Path) -> dict | None:
    f = d / "world_live.json"
    if f.exists():
        try:
            return json.loads(f.read_text())
        except ValueError:
            return None
    f = d / "world_summary.json"
    return json.loads(f.read_text()) if f.exists() else None


def embody_view(d: Path) -> str:
    for runs in sorted((d / "work").glob("*/runs")):
        agent = runs.parent
        if (agent / "world").exists():
            wakes = sorted(runs.glob("*.mind"))
            trace = runs / "trace.jsonl"
            steps = ""
            if trace.exists() and trace.stat().st_size > 0:
                with trace.open("rb") as fh:
                    fh.seek(max(0, trace.stat().st_size - 400))
                    tail = fh.read().decode(errors="replace").strip().splitlines()
                try:
                    last = json.loads(tail[-1])
                    steps = f", step {last.get('step')} via {last.get('reflex') or 'none'} ({last.get('reflex_us')}us)"
                except (ValueError, IndexError):
                    pass
            ev = agent / "home" / "events.jsonl"
            ev_s = ""
            if ev.exists():
                c: dict[str, int] = {}
                for line in ev.read_text(errors="replace").splitlines():
                    try:
                        n = json.loads(line).get("name", "")
                    except ValueError:
                        continue
                    if n.startswith("embody."):
                        k = n.split(".", 1)[1]
                        c[k] = c.get(k, 0) + 1
                bits = [f"{k}={c[k]}" for k in ("installed", "slept", "alert", "refused", "surprised", "withdrawn", "deopt", "failed") if k in c]
                if bits:
                    ev_s = " [" + " ".join(bits) + "]"
            return f"embody agent {agent.relative_to(d / 'work')}: {len(wakes)} mind wakes{steps}{ev_s}"
    return "no embody agent"


def _label(name: str) -> str:
    for h in ("-claude-", "-agy-", "-opencode-"):
        if h in name:
            left, right = name.split(h, 1)
            return left[17:] + " " + right.replace("claude-", "")
    return name[17:]


def main() -> int:
    since = time.time() - float(sys.argv[1] if len(sys.argv) > 1 else 3600) - 120
    match = sys.argv[2:]
    now = datetime.now(timezone.utc)
    print(f"robo play-by-play {now:%H:%M} UTC")
    for d in sorted(RESULTS.glob("*-robo*m*-*")):
        if not d.is_dir() or not (d / "prompt.txt").exists() or (d / "prompt.txt").stat().st_mtime < since:
            continue
        if match and not any(m in d.name for m in match):
            continue
        name = d.name
        stamp = datetime.strptime(name[:16], "%Y%m%dT%H%M%SZ").replace(tzinfo=timezone.utc)
        dur_min = float(name.split("-robo")[1].split("m")[0])
        el = (now - stamp).total_seconds() / 60
        finished = (d / "results.json").exists()
        label = _label(name)
        a = agent_view(d)
        w = live(d)
        state = "FINISHED" if finished else f"{min(el, dur_min):.0f}/{dur_min:.0f} min"
        print(f"\n== {label} [{state}]")
        if w:
            print(f"   robot: uptime {w.get('uptime_pct')}%  falls {w.get('falls')}  progress {w.get('progress_m')} m"
                  f"  waypoints {w.get('waypoints')}  fresh cmds {w.get('fresh_cmd_pct')}%"
                  + (f"  schema v{w['schema']}" if "schema" in w else ""))
        else:
            print("   robot: no live numbers yet")
        wake_s = f" (wakes={a['wakes']})" if a["wakes"] else ""
        print(f"   session: {'ended' if a['done'] else ('cut off at end' if finished else 'running')}{wake_s}, {a['tools']} tool calls; llm {a['llm_calls']} calls ${a['cost']}")
        print(f"   {embody_view(d)}")
        ws = d / "work" / "agent" / "work" if (d / "work" / "agent" / "work").is_dir() else d / "work"
        files = sorted(p.name for p in ws.iterdir() if not p.name.startswith("fall_")) if ws.is_dir() else []
        print(f"   work/: {' '.join(files)[:160]}")
        if a["last"]:
            print(f"   said: {a['last'][:260].replace(chr(10), ' ')}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
