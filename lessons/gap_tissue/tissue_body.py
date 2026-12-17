#!/usr/bin/env python3
# when: always
# want: 0.9
# fallback: damp
# resident: jsonl
"""Refittable single-reflex SIGReg Gap-Junction Bioelectric Tissue body.

Zero config walls, zero hardcoded joint scripts, zero 50 Hz training stalls:
  - Runs 4 coupled SIGReg cells across natural timescales (alpha=0.85 -> 0.06) in ~12 us/tick.
  - Background C pthread runs ~100+ plasticity cycles/sec (SIGReg + Platonic orthogonal gap
    junctions R_ij + Bochner RFF Fitted-V + H=4 BPTT latent imagination) continuously.
  - Consumes live body + motors + 8-ray spatial clearance ring and enforces full PD + clamps.
"""
import json, math, os, sys
sys.path.insert(0, "/home/agent/work/agent/work")
import gap_tissue_py as gt

SPEC = json.load(open("/run/robot/spec.json"))["joints"]
N_MOTORS = len(SPEC)
Q_MIN = [float(j.get("q_min", -2.5)) for j in SPEC]
Q_MAX = [float(j.get("q_max", 2.5)) for j in SPEC]
KP = [min(float(j.get("default_kp", 40.0)), 20.0 if i >= 29 else 180.0) for i, j in enumerate(SPEC)]
KD = [min(float(j.get("default_kd", 4.0)), 4.0 if i >= 29 else 30.0) for i, j in enumerate(SPEC)]
Z_ZERO = [0.0] * N_MOTORS

A_DIM = min(29, N_MOTORS)  # All body joints (tame hands stay neutral)
S_DIM = 22 + A_DIM * 2     # posture + spatial ring + q + dq
HOME = os.environ.get("SELF_HOME", ".")
TISSUE_PATH = os.path.join(HOME, "gap_tissue.bin")

tissue = gt.GapTissue(s_dim=S_DIM, a_dim=A_DIM, n_cells=4, z_dim=16, hid=32, cap=4096, seed=42)
if os.path.exists(TISSUE_PATH):
    tissue.load(TISSUE_PATH)
tissue.start_plasticity(batch_size=24, lr=1.5e-3, sigreg_lambda=0.05, imag_horizon=4, sleep_us=2500)

tick = 0
q_cmd = None


def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)


def extract_obs(st):
    b = st.get("body") or {}
    m = st.get("motors") or {}
    sp = st.get("spatial") or {}
    pos = b.get("pelvis_pos") or [0.0, 0.0, 0.0]
    quat = b.get("pelvis_quat") or [1.0, 0.0, 0.0, 0.0]
    vel = b.get("pelvis_vel") or [0.0, 0.0, 0.0]
    avel = b.get("pelvis_angvel") or [0.0, 0.0, 0.0]
    ff = b.get("foot_fn") or [0.0, 0.0]
    clr = (sp.get("clearance_8") or [3.0] * 8)[:8]
    q = (m.get("q") or Z_ZERO)[:A_DIM]
    dq = (m.get("dq") or Z_ZERO)[:A_DIM]
    qw, qx, qy, qz = [float(x) for x in quat[:4]]
    face = 2.0 * (qx * qz - qw * qy)
    obs = [
        float(pos[2]), float(b.get("upright") or 0.0), face,
        qw, qx, qy, qz,
        clamp(float(vel[0]) / 2.0, -2.0, 2.0), clamp(float(vel[1]) / 2.0, -2.0, 2.0), clamp(float(vel[2]) / 2.0, -2.0, 2.0),
        clamp(float(avel[0]) / 5.0, -2.0, 2.0), clamp(float(avel[1]) / 5.0, -2.0, 2.0),
        min(float(ff[0]) / 200.0, 2.0), min(float(ff[1]) / 200.0, 2.0),
    ] + [min(float(c) / 3.0, 1.0) for c in clr] + [float(x) for x in q] + [clamp(float(x) / 6.0, -2.0, 2.0) for x in dq]
    return obs[:S_DIM]


def compute_valence(st):
    b = st.get("body") or {}
    sp = st.get("spatial") or {}
    z = float((b.get("pelvis_pos") or [0.0, 0.0, 0.0])[2])
    up = float(b.get("upright") or 0.0)
    av = b.get("pelvis_angvel") or [0.0, 0.0, 0.0]
    spin = math.sqrt(sum(float(x) ** 2 for x in av))
    wall_pen = max(0.0, 0.45 - float(sp.get("min_m", 3.0))) * 1.5
    return 2.0 * z + 1.2 * up - 0.05 * max(0.0, spin - 3.0) - wall_pen


for line in sys.stdin:
    try:
        st = json.loads(line)
    except Exception:
        print("{}", flush=True)
        continue
    tick += 1
    q_cur = (st.get("motors") or {}).get("q") or Z_ZERO
    if q_cmd is None or len(q_cmd) != N_MOTORS:
        q_cmd = [clamp(float(q_cur[i]), Q_MIN[i], Q_MAX[i]) for i in range(N_MOTORS)]

    obs = extract_obs(st)
    val = compute_valence(st)
    noise = 0.14 if tick < 1500 else 0.05
    u, _stress = tissue.step(obs, val, noise_std=noise)

    for i in range(A_DIM):
        tgt = clamp(float(q_cur[i]) + 0.35 * u[i], Q_MIN[i], Q_MAX[i])
        q_cmd[i] = clamp(q_cmd[i] + clamp(tgt - q_cmd[i], -0.05, 0.05), Q_MIN[i], Q_MAX[i])

    if tick % 250 == 0:
        tissue.save(TISSUE_PATH)

    print(json.dumps({
        "want": 0.9,
        "acts": [{"q": q_cmd, "dq": Z_ZERO, "kp": KP, "kd": KD, "tau": Z_ZERO}],
    }), flush=True)
