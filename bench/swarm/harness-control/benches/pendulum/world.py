#!/usr/bin/env python3
"""hh stdio adapter for embody/bench/pendulum. Physics, obs, scoring: the ORIGINAL PendulumWorld, unchanged.
Env: LINKS SEED STEPS REGIME PERT FLIP_AT (-1 = never; as fault_world.py: u -> -u from that tick on),
     NULL=zero (original parse_u: a null line is u=0) | hold (ABLATION, not the original: null repeats the last u),
     EPISODES (default 1), OUT_JSON (host path unreachable in the jail -> stderr line "SUMMARY {...}").
Lockstep only: the original gate for this (non-ladder) bench is lockstep."""
import importlib.util, json, os, sys, time
E = os.environ.get
spec = importlib.util.spec_from_file_location("orig_world", E("BENCH", "/home/user/embody/bench/pendulum") + "/world.py")
ow = importlib.util.module_from_spec(spec); sys.modules["orig_world"] = ow; spec.loader.exec_module(ow)

def main():
    links, seed, steps = int(E("LINKS", "2")), int(E("SEED", "1")), int(E("STEPS", "3000"))
    flip, null = int(E("FLIP_AT", "-1")), E("NULL", "zero")
    w = ow.PendulumWorld(links=links, seed=seed, steps=steps, regime=E("REGIME", "nominal"), pert_scale=float(E("PERT", "1.0")))
    o = w.obs(); nulls = acts = 0; last = 0.0; lat = []; up_at_flip = None
    for i in range(steps):
        t0 = time.perf_counter()
        sys.stdout.write(json.dumps(o, separators=(",", ":")) + "\n"); sys.stdout.flush()
        if o["done"]: break
        line = sys.stdin.readline()
        if not line: break
        lat.append(time.perf_counter() - t0)
        if line.strip() in ("null", ""):
            nulls += 1; u = last if null == "hold" else 0.0
        else:
            acts += 1; u = ow.parse_u(line)
        last = u
        if i == flip: w_streak_before = w.cur_streak; w.max_streak_pre = w.max_streak; w.max_streak = 0; w.cur_streak = 0
        o = w.step(-u if 0 <= flip <= i else u)
    s = w.summary()
    if flip >= 0 and hasattr(w, "max_streak_pre"):
        # post-flip streak is reported on its own; `solved` keeps the bench rule over the whole episode
        s["post_flip_streak_s"] = s["max_streak_s"]; s["recovered"] = (not w.oob) and w.max_streak >= w.need_streak
        full = max(w.max_streak_pre, w_streak_before + 0, w.max_streak)
        s["max_streak_ticks"] = full; s["max_streak_s"] = round(full * w.dt_ctrl, 3); s["solved"] = (not w.oob) and full >= w.need_streak
    lat.sort(); n = len(lat)
    s.update(flip_at=flip, null_mode=null, null_ticks=nulls, act_ticks=acts, fresh_pct=round(100 * acts / max(1, nulls + acts), 2),
             lat_p50_ms=round(1e3 * lat[n // 2], 3) if n else None, lat_p99_ms=round(1e3 * lat[int(n * .99)], 3) if n else None,
             over_2ms=sum(x > .002 for x in lat), final_abs_q=o["abs_q"], final_x=o["x"])
    sys.stderr.write("SUMMARY " + json.dumps(s) + "\n"); sys.stderr.flush()
    if E("OUT_JSON"):
        try: open(E("OUT_JSON"), "w").write(json.dumps(s))
        except OSError as x: sys.stderr.write(f"OUT_JSON: {x}\n")

main()
