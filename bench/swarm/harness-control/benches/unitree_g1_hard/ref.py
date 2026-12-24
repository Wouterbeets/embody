#!/usr/bin/env python3
"""No-harness reference: original physics + original control functions in one process, lockstep, act applied in its own tick.
ref.py OUT SEEDS.. ; repair delay in ticks via DELAYS=0,2500 (the tuner keeps running through the outage, as in embody)."""
import json, os, shutil, sys, tempfile
tmp = tempfile.mkdtemp(); E = os.environ.get("EMBODY", "/home/user/embody")
for d in ("unitree_g1", "unitree_g1_hard"):
    shutil.copytree(f"{E}/bench/{d}", f"{tmp}/{d}")
sys.path.insert(0, f"{tmp}/unitree_g1_hard")
import physics, control, run as bench
out = []
for seed in map(int, sys.argv[2:]):
    for arm in ("llm_only", "evo_only", "dual_stack"):
        for delay in ([None] if arm == "evo_only" else [int(x) for x in os.environ.get("DELAYS", "0").split(",")]):
            w = physics.HardUnitreeG1(seed, 60.0); evo = control.G1EvoSlot() if arm != "llm_only" else None; brk = None
            for t in range(w.total_ticks):
                s = json.loads(json.dumps(w.observe()))
                ver, trim = control.resolve_tune(t, evo.step(t, s) if evo else None)
                if "q" not in s and brk is None: brk = t
                m = bench.SMOKE_MAPPING if brk is not None and delay is not None and t >= brk + delay else None
                obs, fw2 = control.decode_state(s, m)
                w.step({"origin": t, "u": control.compute_torques(obs, trim), "version": ver, "trim": trim, "fw2": fw2} if obs else
                       {"origin": t, "u": [0.0] * 29, "version": 0, "trim": control.NOMINAL_TRIM, "fw2": False})
            r = w.summary(); r.pop("windows"); r.update(arm=arm, repair_delay=delay); out.append(r)
            print(seed, arm, delay, r["uptime_pct"], r["pre_fw_uptime_pct"], r["post_fw_uptime_pct"], r["falls"], r["mean_upright_tilt_rad"], flush=True)
json.dump(out, open(sys.argv[1], "w"), indent=1)
shutil.rmtree(tmp)
