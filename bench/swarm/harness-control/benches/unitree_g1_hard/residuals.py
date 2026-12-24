#!/usr/bin/env python3
"""How good is an honest balance bet? Replays the dual_stack reference and scores |pitch(t+h) - (pitch + wy*h*dt)| for ticks that start
upright, against tolerances, plus P(upright at t+h | upright at t). Prints JSON."""
import json, os, shutil, sys, tempfile
tmp = tempfile.mkdtemp(); E = "/home/user/embody"
for d in ("unitree_g1", "unitree_g1_hard"): shutil.copytree(f"{E}/bench/{d}", f"{tmp}/{d}")
sys.path.insert(0, f"{tmp}/unitree_g1_hard")
import physics, control, run as bench
R = {}
for seed in map(int, sys.argv[1:]):
    w = physics.HardUnitreeG1(seed, 60.0); evo = control.G1EvoSlot(); S = []
    for t in range(w.total_ticks):
        s = w.observe(); ver, trim = control.resolve_tune(t, evo.step(t, s)); obs, fw2 = control.decode_state(s, bench.SMOKE_MAPPING)
        S.append((obs["status"] == "ok", obs["rpy"][1], obs["gyro"][1]))
        w.step({"origin": t, "u": control.compute_torques(obs, trim), "version": ver, "trim": trim, "fw2": fw2})
    for h in (1, 25, 50):
        c = [(S[i], S[i + h]) for i in range(len(S) - h) if S[i][0]]
        up = sum(b[0] for a, b in c) / len(c); d = sorted(abs(b[1] - a[1] - a[2] * h * .002) for a, b in c)
        R[f"s{seed}_h{h}"] = {"n": len(c), "upright_kept": round(up, 5), "median_err": round(d[len(d) // 2], 4),
            "miss_rate_by_tol": {tol: round(sum(x > tol for x in d) / len(d), 5) for tol in (.005, .01, .02, .03, .05, .1)}}
print(json.dumps(R, indent=1)); shutil.rmtree(tmp)
