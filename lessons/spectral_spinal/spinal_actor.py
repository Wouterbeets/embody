#!/usr/bin/env python3
# after: tune
# when: always
# want: 0.9
# fallback: damp
# resident: jsonl
"""Refittable tiny L1-cache Spinal NN consumer reflex (# after: tune).

Hot-loads atomic weights written by spinal_learner.py whenever state.tune.version advances,
runs a ~4 us C99 MLP forward pass to compute smooth residual joint targets around a safe
nominal posture, and enforces explicit hardware clamps (q_min/q_max, kp, kd, dq=0, tau=0).
"""
import json, os, sys
sys.path.insert(0, "/home/agent/work/agent/work")
import spectral_py as sp

SPEC = json.load(open("/run/robot/spec.json"))["joints"]
Q_MIN = [float(j.get("q_min", -2.5)) for j in SPEC]
Q_MAX = [float(j.get("q_max", 2.5)) for j in SPEC]
DEF_KP = [float(j.get("default_kp", 40.0)) for j in SPEC]
DEF_KD = [float(j.get("default_kd", 4.0)) for j in SPEC]
N_MOTORS = len(SPEC)

S_DIM, A_DIM = 24, 15
actor = sp.SpectralAgent(s_dim=S_DIM, a_dim=A_DIM, hid=48, feat_dim=32, cap=32, seed=42)
loaded_ver = -1
Z43 = [0.0] * N_MOTORS


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def extract_state(st):
    b = st.get("body") or {}
    m = st.get("motors") or {}
    q = (m.get("q") or Z43)[:A_DIM]
    pos = b.get("pelvis_pos") or [0.0, 0.0, 0.0]
    quat = b.get("pelvis_quat") or [1.0, 0.0, 0.0, 0.0]
    up = float(b.get("upright") or 0.0)
    ff = b.get("foot_fn") or [0.0, 0.0]
    return ([float(pos[2]), up, float(quat[0]), float(quat[1]), float(quat[2]), float(quat[3]),
             min(float(ff[0]) / 200.0, 2.0), min(float(ff[1]) / 200.0, 2.0), 0.0] + [float(x) for x in q])[:S_DIM]


for line in sys.stdin:
    try:
        st = json.loads(line)
    except Exception:
        print("{}", flush=True)
        continue
    tune = st.get("tune") or {}
    ver = int(tune.get("version") or 0)
    wpath = tune.get("weights") or ""
    if ver > loaded_ver and wpath and os.path.exists(wpath):
        if actor.load_actor(wpath):
            loaded_ver = ver

    s = extract_state(st)
    noise = float(tune.get("noise") or 0.0)
    alpha = clamp(float(tune.get("alpha") or 0.35), 0.05, 1.0)
    u = actor.act(s, noise_std=noise)

    q_cur = (st.get("motors") or {}).get("q") or Z43
    q_cmd = list(q_cur)
    for i in range(A_DIM):
        q_cmd[i] = clamp(float(q_cur[i]) + alpha * u[i], Q_MIN[i], Q_MAX[i])
    kp = [min(k, 25.0) if i >= 29 else min(k, 200.0) for i, k in enumerate(DEF_KP)]
    kd = [min(d, 5.0) if i >= 29 else min(d, 35.0) for i, d in enumerate(DEF_KD)]

    print(json.dumps({
        "act": {"q": q_cmd, "dq": Z43, "kp": kp, "kd": kd, "tau": Z43},
    }), flush=True)
