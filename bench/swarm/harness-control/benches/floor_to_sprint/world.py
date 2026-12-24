#!/usr/bin/env python3
"""hh stdio adapter around the ORIGINAL FloorToSprintWorld (physics, noise, stages unchanged, no camera).

LOCKSTEP=1 (default): one action per tick; the 200 ms command watchdog runs on simulated time.
LOCKSTEP=0: wall clock at 500 Hz; ticks nobody answered keep the last command until the bench's watchdog trips.
A `null` action is "no command this tick": the bench's zero-order hold and watchdog decide what the motors do.

State line = the bench's combined telemetry, with task.{upright,stage,stage_idx} also at top level because hh
expectations only see top-level keys. An action may be a list / {"u": [...]} (sent verbatim to command()), and may
carry {"ask": {name: [path, op, value]}}: comparisons over the SAME telemetry line, answered as top-level booleans
in every later state until replaced. That is the tolerance hh's exact match lacks; it adds no hidden state.
SUBJECTS=skill (default) or plan,skill or "": every SKILL_EVERY ticks one extra line per named subject is sent before
the tick's "spine" line, so slow phase bets can stay pending while the 500 Hz spine bets keep commanding torque.
"""
import json, os, select, sys, time
E = os.environ.get
BENCH = E("BENCH", "floor_to_sprint")
SRC = E("BENCH_DIR", f"/home/user/embody/bench/{BENCH}")
if BENCH == "unitree_g1" and not os.access(SRC + "/assets", os.W_OK):   # the bench writes its scene XML next to the
    import shutil                                                       # assets; the jail mounts them read-only
    SRC = shutil.copytree(SRC, "/tmp/bench_copy", dirs_exist_ok=True)
sys.path.insert(0, SRC)
OPS = {">": lambda a, b: a > b, "<": lambda a, b: a < b,
       "abs<": lambda a, b: abs(a) < b, "abs>": lambda a, b: abs(a) > b,
       # vectors: distance from a stated point, ["limbs.p.3", "far>", [[x, y, z], d]]
       "far>": lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b[0])) > b[1] ** 2,
       "far<": lambda a, b: sum((x - y) ** 2 for x, y in zip(a, b[0])) < b[1] ** 2}


def look(s, path):
    for k in path.split("."):
        s = s[int(k)] if isinstance(s, list) else s[k]
    return s


def make():
    a = dict(seed=int(E("SEED", "1")), total_s=float(E("DURATION_S", "60")), start_pose="supine", shuffle=True,
             watchdog_ms=200.0)
    if BENCH == "unitree_g1":
        from world import UnitreeG1World as W
    else:
        from world import FloorToSprintWorld as W
    return W(**a)


def main():
    lock, every = E("LOCKSTEP", "1") == "1", int(E("SKILL_EVERY", "10"))
    subjects = [x for x in E("SUBJECTS", "skill").split(",") if x]  # slow subjects; "" = one plain state per tick
    here = os.path.dirname(os.path.abspath(__file__))
    sys.path[:] = [p for p in sys.path if os.path.abspath(p or ".") != here]  # `import world` = the bench's
    sys.modules.pop("world", None)
    w = make()
    asks = {}
    out, inp = sys.stdout, os.fdopen(os.dup(0), "rb", 0)
    w.watch = None

    def state():
        s = w.obs_bundle()[0]
        for k in ("upright", "stage", "stage_idx"):
            s[k] = s["task"][k]
        return state_flags(s)

    def state_flags(s):
        for k, (path, op, v) in asks.items():
            try:
                s[k] = bool(OPS[op](look(s, path), v))
            except (KeyError, IndexError, TypeError, ValueError):
                s[k] = None
        return s

    def send(s):
        out.write(json.dumps(s, separators=(",", ":")) + "\n"); out.flush()

    def take(line, now):
        a = json.loads(line)
        if isinstance(a, dict):
            if isinstance(a.get("ask"), dict):
                asks.update(a["ask"])
            a = a.get("u")
        if a is not None:
            w.command(a, now)

    buf, lat, t0 = b"", [], time.perf_counter()

    def readline():
        nonlocal buf
        while b"\n" not in buf:
            c = os.read(inp.fileno(), 65536)
            if not c:
                return None
            buf += c
        line, _, buf = buf.partition(b"\n")
        return line

    end = False
    if lock:
        while w.t < w.total and not end:
            s = state(); a0 = time.perf_counter()
            if subjects and w.t % every == 0:
                for name in subjects:
                    send(dict(s, subject=name))
                    l = readline()
                    if l is None: end = True; break
                    take(l, w.t / 500.0)
                    if asks: s = state_flags(s)
                if end: break
            send(dict(s, subject="spine") if subjects else s)
            l = readline()
            if l is None: break
            lat.append(time.perf_counter() - a0)
            take(l, w.t / 500.0)
            w.tick(w.t / 500.0, True)
    else:
        todo, last_slow, waiting, sent = [], -10 ** 9, False, 0.0

        def ask_next():                      # always the newest state, one line in flight, no backlog
            nonlocal todo, last_slow, waiting, sent
            if not todo:
                slow = subjects and w.t - last_slow >= every
                if slow: last_slow = w.t
                todo = (list(subjects) if slow else []) + (["spine"] if subjects else [None])
            name = todo.pop(0); s = state()
            send(dict(s, subject=name) if name else s); sent = time.perf_counter(); waiting = True

        ask_next(); start = time.perf_counter()
        while w.t < w.total and not end:
            due = start + w.t / 500.0
            while True:
                left = due - time.perf_counter()
                r, _, _ = select.select([inp], [], [], max(0, left))
                if r:
                    c = os.read(inp.fileno(), 65536)
                    if not c: end = True; break
                    buf += c
                    if b"\n" in buf:
                        l, _, buf = buf.partition(b"\n"); waiting = False
                        if not todo: lat.append(time.perf_counter() - sent)
                        take(l, time.perf_counter())
                        if todo: ask_next()
                if left <= 0: break
            if end: break
            w.tick(time.perf_counter(), True)
            if not waiting: ask_next()
    s = w.summary(); lat.sort()
    s["hh"] = dict(lockstep=lock, subjects=subjects, wall_s=round(time.perf_counter() - t0, 2), acts=len(lat),
                   acts_per_tick=round(len(lat) / max(1, w.t), 3),
                   latency_ms_p50=round(1e3 * lat[len(lat) // 2], 3) if lat else None,
                   latency_ms_p99=round(1e3 * lat[int(len(lat) * .99)], 3) if lat else None)
    if E("OUT_JSON"):
        open(E("OUT_JSON"), "w").write(json.dumps(s, indent=1))
    sys.stderr.write("SUMMARY " + json.dumps(s) + "\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
