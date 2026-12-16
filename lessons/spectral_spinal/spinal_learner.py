#!/usr/bin/env python3
# owns: tune
# when: always
# want: 0.9
# resident: jsonl
"""Refittable online Spectral Representation RL cerebellum (# owns: tune).

Learns the reward-free transition PMI spectral basis P(s'|s,a)/P(s') ~= <phi(s,a), mu(s')>
continuously from live (s_t, a_t, s_{t+1}, r_t) transitions (zero resets needed), solves
instant linear action-values Q^pi(s,a) = <phi(s,a), eta^pi> + elliptical UCB novelty
sqrt(phi^T Sigma^-1 phi), trains a tiny L1-cache spinal actor MLP via analytical PG through
phi(s,a), and atomically publishes weights to SELF_HOME/spinal_actor.bin for # after: tune.
"""
import json, math, os, sys
sys.path.insert(0, "/home/agent/work/agent/work")
import spectral_py as sp

HOME = os.environ.get("SELF_HOME", ".")
WEIGHT_PATH = os.path.join(HOME, "spinal_actor.bin")
S_DIM, A_DIM = 24, 15  # Adapt S_DIM / A_DIM to your body's compact state & active motor subset

agent = sp.SpectralAgent(s_dim=S_DIM, a_dim=A_DIM, hid=48, feat_dim=32, cap=4096, ridge=1.0, seed=42)
if os.path.exists(WEIGHT_PATH):
    agent.load_actor(WEIGHT_PATH)

prev_s = None
prev_a = None
tick = 0
version = 0
ema_r = 0.0
last_loss = 0.0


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
    """Rung reward r(s) — swap cleanly when Hermes climbs rungs; phi/mu keeps all dynamics."""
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

    # Recover last applied action from echoed state or fall back to current actor output
    a_echo = (st.get("spinal") or {}).get("a")
    if prev_s is not None and prev_a is not None:
        agent.push(prev_s, prev_a, s, r)

    # Online training budget: amortized so 50 Hz ticks stay well below 20 ms
    if agent.size >= 64 and tick % 10 == 0:
        last_loss = agent.train_spectral(batch_size=24, lr=1.5e-3, reg=0.02)
    if agent.size >= 128 and tick % 50 == 0:
        agent.fit_q(gamma=0.92, max_samples=384)
        for _ in range(4):
            agent.train_actor(batch_size=24, lr=2e-3, beta_ucb=0.25)
        version += 1
        agent.save_actor(WEIGHT_PATH)

    a_now = a_echo if (isinstance(a_echo, list) and len(a_echo) == A_DIM) else agent.act(s, noise_std=0.0)
    q_val, nov = agent.q_and_novelty(s, a_now)
    prev_s, prev_a = s, list(a_now)

    out = {
        "act": {
            "version": version,
            "weights": WEIGHT_PATH,
            "s_dim": S_DIM,
            "a_dim": A_DIM,
            "noise": 0.15 if agent.size < 1000 else 0.06,
            "alpha": 0.45,
            "q": round(q_val, 3),
            "novelty": round(nov, 3),
            "loss": round(last_loss, 3),
            "ema_r": round(ema_r, 3),
            "buf": agent.size,
        }
    }
    print(json.dumps(out), flush=True)
