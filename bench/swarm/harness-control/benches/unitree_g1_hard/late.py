#!/usr/bin/env python3
"""Lockstep, no harness, repair after 5 s: what do answers that miss their tick cost? A late act is applied one tick later.
late.py OUT ; LATE = share of ticks late, BURST = mean run length"""
import json, os, random, shutil, sys, tempfile
from concurrent.futures import ProcessPoolExecutor
E = os.environ.get("EMBODY", "/home/user/embody")


def setup():  # one copy per process: the bench writes its scene next to its assets
    tmp = tempfile.mkdtemp(dir=os.environ["LATE_TMP"])
    for d in ("unitree_g1", "unitree_g1_hard"): shutil.copytree(f"{E}/bench/{d}", f"{tmp}/{d}")
    sys.path.insert(0, f"{tmp}/unitree_g1_hard")


def cell(x):
    seed, share, burst, rs, delay = x
    import physics, control, run as bench
    w = physics.HardUnitreeG1(seed, 60.0); evo = control.G1EvoSlot(); brk = None; R = random.Random(rs); left = 0; held = None
    for t in range(w.total_ticks):
        s = json.loads(json.dumps(w.observe())); ver, trim = control.resolve_tune(t, evo.step(t, s))
        if "q" not in s and brk is None: brk = t
        obs, fw2 = control.decode_state(s, bench.SMOKE_MAPPING if brk is not None and t >= brk + delay else None)
        act = {"origin": t, "u": control.compute_torques(obs, trim), "version": ver, "trim": trim, "fw2": fw2} if obs else None
        if left == 0 and R.random() < share / burst: left = burst
        if left: left -= 1; w.step(held); held = act
        else: w.step(act); held = None
    r = w.summary()
    return dict(seed=seed, late=share, burst=burst, rng=rs, delay=delay, up=r["uptime_pct"], pre=r["pre_fw_uptime_pct"], post=r["post_fw_uptime_pct"], falls=r["falls"])


if __name__ == "__main__":
    jobs = [(s, p, b, r, d) for s, d in ((501, 2500), (502, 2500)) for p, b in ((.001, 1), (.03, 1), (.03, 5), (.1, 5)) for r in range(6)]
    os.environ["LATE_TMP"] = tempfile.mkdtemp()
    with ProcessPoolExecutor(4, initializer=setup) as ex: rows = list(ex.map(cell, jobs))
    json.dump(rows, open(sys.argv[1], "w"), indent=1)
    shutil.rmtree(os.environ["LATE_TMP"])
    import collections
    g = collections.defaultdict(list)
    for r in rows: g[r["late"], r["burst"]].append(r)
    for k, v in g.items(): print(k, "up %.1f pre %.1f post %.1f" % tuple(sum(q[c] for q in v) / len(v) for c in ("up", "pre", "post")), sorted(q["up"] for q in v))
