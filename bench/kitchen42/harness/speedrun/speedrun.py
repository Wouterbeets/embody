import glob
import json
import os
import shutil
import signal
import subprocess
import sys
import time
from pathlib import Path

import run

D = run.D
STUCK_S, RETRY_S, KITCHEN_S = 300, 180, 3600
STUCK_VISIT_S, REVIEW_VISIT_S = 1500.0, 1200.0
FIRST_CAP_S, FIRST_GRACE_S = 5400, 720
LEDGER = D / "ledger.jsonl"
BODY_EXT = {".py", ".bin", ".so", ".c", ".h", ".json", ".txt", ".dat", ".pkl"}
KEEP_OUT = {"task_origin.json"}


def say(text):
    print(f"{time.strftime('%F %T')} [speedrun] {text}", flush=True)


def fresh_dirs():
    for p in ("private", "view/retina", "view/ateam", "history", "archive", "state/archive", "state/inbox", "state/cortex", "work/state"):
        (D / p).mkdir(parents=True, exist_ok=True)
    for h in ("install", "sleep", "graduate"):
        (D / "work" / h).write_text("")


def carry(src, rev, extra):
    fresh_dirs()
    n = 0
    for p in sorted((src / "archive" / rev).iterdir()):
        if p.is_file() and p.suffix in BODY_EXT:
            shutil.copy2(p, D / "work" / p.name)
            n += 1
    cortex = src / "state" / "cortex"
    if cortex.is_dir():
        for p in cortex.iterdir():
            if p.name in KEEP_OUT:
                continue
            q = D / "state" / "cortex" / p.name
            shutil.copytree(p, q, dirs_exist_ok=True) if p.is_dir() else shutil.copy2(p, q)
    if (src / "state/jepa.bin").is_file():
        shutil.copy2(src / "state/jepa.bin", D / "state/jepa.bin")
    events = run._collect_durable_events(src / "state") + extra
    with (D / "state/events.jsonl").open("w") as f:
        for e in events:
            f.write(json.dumps(e, separators=(",", ":")) + "\n")
    say(f"carried {n} body files at {rev} and {len(events)} events from {src.name}")


def put_away(name):
    dst = D / "kitchens" / name
    dst.mkdir(parents=True)
    for n in ("private", "view", "history", "archive", "state", "work", "world_live.json", "world_summary.json", "world.ready"):
        if (D / n).exists():
            shutil.move(str(D / n), str(dst / n))
    (D / "sock/install.sock").unlink(missing_ok=True)
    return dst


def costs():
    usd, calls, out_tok, unpriced = 0.0, 0, 0, 0
    for f in glob.glob(str(D / "private" / "*.jsonl")):
        if not Path(f).name.startswith(("stuck", "review")):
            continue
        priced, ids = False, {}
        for line in open(f, errors="replace"):
            if '"type":"assistant"' in line:
                try:
                    m = json.loads(line)["message"]
                    ids[m["id"]] = m["usage"].get("output_tokens", 0)
                except (ValueError, KeyError):
                    pass
            elif '"total_cost_usd"' in line:
                try:
                    r = json.loads(line)
                    if r.get("type") == "result":
                        usd += float(r.get("total_cost_usd") or 0)
                        priced = True
                except ValueError:
                    pass
        calls += len(ids)
        out_tok += sum(ids.values())
        unpriced += not priced
    return dict(usd=round(usd, 2), llm_calls=calls, visits_without_price=unpriced)


def header(kind, k, live, alone, visit):
    done = live.get("tasks_done") or {}
    past = [json.loads(l) for l in LEDGER.read_text().splitlines()] if LEDGER.exists() else []
    board = [{x: r[x] for x in ("kitchen", "score", "alone", "minutes", "wakes", "usd", "falls")} for r in past[-8:]]
    text = (f"\n---\n## Wake Header — Kitchen {k['n']} of tonight (layout {k['layout']}, style {k['style']}, seed {k['seed']}) — {kind.upper()} visit {visit}\n"
            f"Time in this kitchen: {live.get('wall_s', 0):.0f}s. Status: {run.status_brief()}\nTasks solved (seconds): {json.dumps(done)}\n"
            f"Solved before anyone was woken here: {alone}. Now at: {live.get('task')}. Falls: {live.get('fall_count')}.\n"
            f"Last kitchens: {json.dumps(board)}\n\n")
    if kind == "stuck":
        return text + ("**The body is stuck.** No new task for at least five minutes. Query Self first (`python3 inspect_self.py`), look at `/live/latest.json`, `/history` and `snap.jpg` "
                       "(`python3 /kit/snap.py --retina /live/retina/retina.bin -o snap.jpg`), find the cause, fix it in general, prove it, install it. You have 25 minutes. "
                       "End your turn as soon as the body is moving again and the lesson is saved.\n")
    return text + ("**8 of 8. This kitchen is done.** Look back once: what cost the most here and would again elsewhere? Improve that one thing, or leave the body alone. "
                   "Save one finding, tidy what needs tidying, and end your turn. The body then walks into the next kitchen exactly as installed. You have 20 minutes.\n")


def kitchen(k, deadline):
    run.LAYOUT, run.STYLE, run.SEED = k["layout"], k["style"], k["seed"]
    (D / "world.ready").unlink(missing_ok=True)
    world, bridge, start_bridge, wlog, cerr = run._start_world_and_bridge(run.DURATION, f"k{k['n']:03d}")
    mission = run.render_mission()
    visits, wakes, alone, best, last, t8, awake, hold = 0, 0, None, 0, 0.0, None, 0.0, 0.0
    why = "world_ended"

    def visit(kind, cap):
        nonlocal visits, wakes, awake, hold
        visits += 1
        live = run.read_world_live()
        tag = f"{kind}{visits:02d}"
        rc, dur, _ = run.run_visit(tag, D / "work", mission + header(kind, k, live, alone, visits), timeout_s=cap)
        awake += dur
        if dur < 12 and rc:
            hold = time.monotonic() + 600
            say(f"{tag} failed at once (rc {rc}); no wakes for 10 minutes")
            return False
        wakes += 1
        run.consolidate_and_wipe_scratch(tag, 1e6)
        return True

    try:
        while world.poll() is None:
            if bridge.poll() is not None:
                bridge = start_bridge()
            live = run.read_world_live()
            wall, score = float(live.get("wall_s", 0)), int(live.get("score", 0) or 0)
            if score > best:
                best, last = score, max((live.get("tasks_done") or {"": wall}).values())
                say(f"kitchen {k['n']} score {score}/8 at {last:.0f}s")
            if score >= 8:
                t8 = t8 or last
                alone = score if alone is None else alone
                if time.monotonic() < hold:
                    time.sleep(15)
                    if wall < t8 + 900:
                        continue
                    why = "solved_without_review"
                    break
                if visit("review", REVIEW_VISIT_S):
                    why = "solved"
                    break
                continue
            if wall >= KITCHEN_S or time.time() >= deadline:
                why = "time_up" if wall >= KITCHEN_S else "morning"
                break
            idle = wall - last if not visits else min(wall - last, wall - k.get("back", 0) + STUCK_S - RETRY_S)
            if idle >= STUCK_S and KITCHEN_S - wall > 240 and time.monotonic() >= hold:
                alone = score if alone is None else alone
                visit("stuck", min(STUCK_VISIT_S, KITCHEN_S - wall, max(60, deadline - time.time())))
                k["back"] = float(run.read_world_live().get("wall_s", wall))
            time.sleep(4)
        rev, live = run._final_revision(), run.read_world_live()
    finally:
        run._stop_procs(bridge, world)
        wlog.close()
        cerr.close()
    st = json.loads((D / "view/status.json").read_text())
    clip = D / "private/clip_resets.jsonl"
    row = dict(kitchen=k["n"], layout=k["layout"], style=k["style"], seed=k["seed"], end=why, score=int(live.get("score", 0)), alone=best if alone is None else alone,
               minutes_to_8=round(t8 / 60, 1) if t8 else None, minutes=round(float(live.get("wall_s", 0)) / 60, 1), tasks_done=live.get("tasks_done"),
               falls=live.get("fall_count"), guard_moves=len(clip.read_text().splitlines()) if clip.exists() else 0, wakes=wakes, minutes_awake=round(awake / 60, 1),
               installs=st.get("installs"), revision=rev, ended=time.strftime("%F %T"), **costs())
    with LEDGER.open("a") as f:
        f.write(json.dumps(row) + "\n")
    say(f"kitchen {k['n']} finished: {json.dumps(row)}")
    return rev, row


def event(row):
    return {"by": "harness", "via": "hear", "name": "kitchen.finished", "payload": row}


def stop_first(src):
    unit = src.name
    t0 = time.monotonic()
    t8 = None
    while subprocess.run(["systemctl", "--user", "is-active", "--quiet", unit]).returncode == 0:
        try:
            live = json.loads((src / "world_live.json").read_text())
        except (OSError, ValueError):
            live = {}
        if int(live.get("score", 0) or 0) >= 8 and t8 is None:
            t8 = time.monotonic()
            say("first kitchen is 8/8; giving its visitor 12 minutes to look back")
        slept = src / "private/visits.jsonl"
        if t8 and (time.monotonic() - t8 > FIRST_GRACE_S or (slept.exists() and slept.stat().st_mtime > time.time() - (time.monotonic() - t8))):
            break
        if float(live.get("wall_s", 0)) > FIRST_CAP_S:
            say("first kitchen reached its time limit")
            break
        time.sleep(5)
    subprocess.run([sys.executable, "-B", str(src / "stop_at.py"), "0"], timeout=1000)
    live = json.loads((src / "world_live.json").read_text())
    st = json.loads((src / "view/status.json").read_text())
    return st["revision"], dict(kitchen=1, layout=4, style=4, seed=42, end="first", score=live["score"], alone=None, tasks_done=live["tasks_done"], minutes_to_8=None,
                                minutes=round(live["wall_s"] / 60, 1), falls=live["fall_count"], guard_moves=None, wakes=None, usd=None, installs=st.get("installs"), revision=st["revision"], ended=time.strftime("%F %T"))


def main():
    src, plan, deadline = Path(sys.argv[1]), json.loads(Path(sys.argv[2]).read_text()), float(sys.argv[3])
    rev, row = stop_first(src)
    with LEDGER.open("a") as f:
        f.write(json.dumps(row) + "\n")
    intent = {"by": "operator", "via": "hear", "name": "intent.declared", "payload": {
        "name": "kitchen_speedrun", "summary": "TOP PRIORITY tonight: one new kitchen after another with the same body; clear as much as possible of each before anyone is woken",
        "detail": "See MISSION in the wake prompt. Fix causes, not kitchens. Layouts 51 to 60 stay sealed. kitchen.finished events hold time, wakes and cost per kitchen."}}
    carry(src, rev, [event(row), intent])
    for i, k in enumerate(plan):
        if time.time() > deadline - 600:
            break
        k = dict(k, n=i + 2)
        say(f"kitchen {k['n']}: layout {k['layout']} style {k['style']} seed {k['seed']}")
        try:
            rev, row = kitchen(k, deadline)
        except Exception as exc:
            say(f"kitchen {k['n']} broke: {exc!r}")
            row = dict(kitchen=k["n"], layout=k["layout"], style=k["style"], seed=k["seed"], end=f"broke: {exc!r}"[:200], score=0, alone=None, minutes=None, wakes=None, usd=None, falls=None)
            with LEDGER.open("a") as f:
                f.write(json.dumps(row) + "\n")
            if not any((D / "archive").glob("r*")):
                (D / "archive" / "r000").mkdir(parents=True)
                for p in (D / "work").iterdir():
                    if p.is_file() and p.suffix in BODY_EXT:
                        shutil.copy2(p, D / "archive/r000" / p.name)
            rev = run._final_revision()
        old = put_away(f"{k['n']:03d}-layout{k['layout']}")
        carry(old, rev, [event(row)])
    rows = [json.loads(l) for l in LEDGER.read_text().splitlines()]
    good = [r for r in rows if r["score"] == 8]
    (D / "SUMMARY.json").write_text(json.dumps(dict(kitchens=len(rows), solved=len(good), final_revision_from=str(old) if rows[1:] else str(src), rows=rows), indent=1) + "\n")
    run._notify("Kitchen speedrun finished", f"{len(good)} of {len(rows)} kitchens fully solved")
    say("done")


if __name__ == "__main__":
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    main()
