#!/usr/bin/env python3
# owns: tune
# when: always
# want: 0.9
# resident: jsonl
"""Refittable online LeJEPA (SIGReg) + LeWorldModel cerebellum (# owns: tune).

Learns an end-to-end latent world model z = enc(s), z_hat' = z + pred(z, a) continuously
from unbroken (s_t, a_t, s_{t+1}, r_t) life using ONLY two loss terms:
  L_LeWM = L_pred + lambda * SIGReg([z_t; z_{t+1}])
Zero stop-gradient, zero EMA, zero negative pairs, zero resets required.

Solves closed-form rotation-invariant reward & Fitted-V probes on N(0, I) latents,
distills multi-step latent CEM plans + analytical imagination gradients into a tiny
~4 us L1-cache spinal actor MLP (SELF_HOME/lewm_actor.bin), and emits calibrated
Violation-of-Expectation surprise_z telemetry for embody's wake-on-surprise loop.
"""
import json, os, sys
sys.path.insert(0, "/home/agent/work/agent/work")
import lejepa_py as lw

HOME = os.environ.get("SELF_HOME", ".")
ACTOR_PATH = os.path.join(HOME, "lewm_actor.bin")
WORLD_PATH = os.path.join(HOME, "lewm_world.bin")
S_DIM, A_DIM = 24, 15  # Adapt S_DIM / A_DIM to your body's state & active motor subset

agent = lw.LeWorldAgent(s_dim=S_DIM, a_dim=A_DIM, hid=48, z_dim=32, cap=4096, ridge=1.0, seed=42)
if os.path.exists(WORLD_PATH):
    agent.load_world(WORLD_PATH)
elif os.path.exists(ACTOR_PATH):
    agent.load_actor(ACTOR_PATH)

prev_s = None
prev_a = None
tick = 0
version = 0
ema_r = 0.0
last_pred = 0.0
last_sigreg = 0.0
last_surp_mse = 0.0
last_surp_z = 0.0


def extract_state(st):
    """Compact bounded state vector s[S_DIM] — adapt to your world telemetry."""
    b = st.get("body") or {}
    m = st.get("motors") or {}
    q = (m.get("q") or [0.0] * 43)[:A_DIM]
    pos = b.get("pelvis_pos") or [0.0, 0.0, 0.0]
    quat = b.get("pelvis_quat") or [1.0, 0.0, 0.0, 0.0]
    up = float(b.get("upright") or 0.0)
    ff = b.get("foot_fn") or [0.0, 0.0]
    feat = [float(pos[2]), up, float(quat[0]), float(quat[1]), float(quat[2]), float(quat[3]),
            min(float(ff[0]) / 200.0, 2.0), min(float(ff[1]) / 200.0, 2.0), 0.0] + [float(x) for x in q]
    return feat[:S_DIM]


def compute_reward(st):
    """Rung reward r(s) — swap cleanly when Hermes climbs rungs; enc/pred keep all physics."""
    b = st.get("body") or {}
    z = float((b.get("pelvis_pos") or [0.0, 0.0, 0.0])[2])
    up = float(b.get("upright") or 0.0)
    return z + 0.5 * up


for line in sys.stdin:
    try:
        st = json.loads(line)
    except Exception:
        print("{}", flush=True)
        continue
    tick += 1
    s = extract_state(st)
    r = compute_reward(st)
    ema_r = 0.98 * ema_r + 0.02 * r

    a_echo = (st.get("spinal") or {}).get("a")
    if prev_s is not None and prev_a is not None:
        last_surp_mse, last_surp_z = agent.surprise(prev_s, prev_a, s, update_stats=True)
        agent.push(prev_s, prev_a, s, r)

    # Online training budget: amortized so 50 Hz ticks stay well below 20 ms
    if agent.size >= 64 and tick % 10 == 0:
        _, last_pred, last_sigreg = agent.train_world(
            batch_size=32, lr=1.5e-3, sigreg_lambda=0.05, n_proj=64
        )
    if agent.size >= 128 and tick % 50 == 0:
        agent.fit_value(gamma=0.92, max_samples=384)
        for _ in range(4):
            agent.train_actor(batch_size=32, lr=2e-3, gamma=0.92)
        # Also distill one multi-step CEM MPC plan into the ~4 us spinal actor
        a_seed = agent.act(s, noise_std=0.0)
        a_mpc, _ = agent.plan_reward_cem(
            s, a_init=a_seed, horizon=4, gamma=0.92, init_std=0.35, n_samples=48, n_elites=8, iters=2
        )
        agent.imitate_step(s, a_mpc, lr=3e-3)
        version += 1
        agent.save_actor(ACTOR_PATH)
        if tick % 250 == 0:
            agent.save_world(WORLD_PATH)

    a_now = a_echo if (isinstance(a_echo, list) and len(a_echo) == A_DIM) else agent.act(s, noise_std=0.0)
    prev_s, prev_a = s, list(a_now)

    out = {
        "act": {
            "version": version,
            "weights": ACTOR_PATH,
            "world_weights": WORLD_PATH,
            "s_dim": S_DIM,
            "a_dim": A_DIM,
            "noise": 0.15 if agent.size < 1000 else 0.06,
            "alpha": 0.45,
            "val": round(agent.value(s), 3),
            "pred_loss": round(last_pred, 4),
            "sigreg": round(last_sigreg, 3),
            "surprise_mse": round(last_surp_mse, 4),
            "surprise_z": round(last_surp_z, 2),
            "ema_r": round(ema_r, 3),
            "buf": agent.size,
        }
    }
    print(json.dumps(out), flush=True)
