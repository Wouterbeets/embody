#!/usr/bin/env python3
"""Causal Fork World-Model Assay: counterfactual proper scoring + latent causal ablation.

Freezes the same authored fold predictor on matched observation histories, forks the
simulator across EVERY admissible action (including no-op), scores held-out predictions
BEFORE revealing outcomes, and tests whether hidden fold memory is causally used.
"""

import json
import math
import random
import statistics
import sys
from pathlib import Path

SELF_DIR = Path.home() / 'self-primitives'
EMBODY_DIR = Path(__file__).resolve().parents[1]
for p in (str(SELF_DIR), str(EMBODY_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from embody import Loop  # noqa: E402
from local import LocalRuntime, MemoryLog  # noqa: E402
from self import Self, project  # noqa: E402

OUTCOMES = (-1, 0, 1)


def normalize_probs(raw):
    """Normalize a predicted distribution over {-1, 0, 1} into strictly positive proper probs."""
    if not isinstance(raw, dict):
        return {-1: 1 / 3, 0: 1 / 3, 1: 1 / 3}
    vals = {k: max(0.0, float(raw.get(k, 0.0))) for k in OUTCOMES}
    total = sum(vals.values())
    if total <= 0.0:
        return {-1: 1 / 3, 0: 1 / 3, 1: 1 / 3}
    # Smooth slightly with 1e-4 floor so log-loss is finite without distorting Brier.
    eps = 1e-4
    return {k: (vals[k] / total) * (1.0 - 3 * eps) + eps for k in OUTCOMES}


def brier(probs, y_true):
    return sum((probs[k] - (1.0 if k == y_true else 0.0)) ** 2 for k in OUTCOMES)


def nll(probs, y_true):
    return -math.log(max(1e-6, probs[y_true]))


def acc(probs, y_true):
    best = max(OUTCOMES, key=lambda k: (probs[k], -abs(k)))
    return 1.0 if best == y_true else 0.0


def compile_predictor(source_code):
    ns = {}
    exec(source_code, ns)
    return {
        'initial': ns['initial'],
        'update': ns['update'],
        'predict': ns['predict'],
        'propose': ns.get('propose'),  # optional embody.Loop readout for trust-vs-collapse check
    }


def generate_trajectory(world, n_steps, seed, *, accounts=()):
    """Run a deterministic exploratory life logged via unmodified Self, saving fork snapshots."""
    rng = random.Random(seed)
    w = world.clone()
    log = MemoryLog()
    me = Self(log, LocalRuntime(), by='explorer')
    me.want('understand', f'predict target channel {w.y_name}')
    for acc in accounts:
        me.learn(acc)

    snapshots = []  # list of (t, world_clone, obs_t, events_through_t, hidden_sig)
    obs = w.observe()
    for t in range(n_steps):
        snapshots.append((t, w.clone(), dict(obs), list(me.history), w.hidden_signature()))
        action = rng.choice(w.admissible_actions)
        next_obs, dy = w.step(action)
        me.hear({
            'name': 'world.step',
            'payload': {
                't': t,
                'obs': obs,
                'action': action,
                'next_obs': next_obs,
                'target_channel': w.y_name,
                'admissible': list(w.admissible_actions),
            },
        })
        obs = next_obs
    return me, snapshots


def build_source_account(world, n_steps, seed, *, intent='source life'):
    """Simulate a source body life and export an inert account via Self.give()."""
    me, _ = generate_trajectory(world, n_steps, seed)
    return me.give(intent)


def _baseline_probs(kind, history_steps, obs_t, action):
    if kind == 'persistence':
        return normalize_probs({-1: 0.01, 0: 0.98, 1: 0.01})
    if kind == 'action_blind':
        counts = {-1: 1.0, 0: 1.0, 1: 1.0}
        for s in history_steps:
            y_ch = s['target_channel']
            dy = s['next_obs'][y_ch] - s['obs'][y_ch]
            if dy in counts:
                counts[dy] += 1.0
        return normalize_probs(counts)
    if kind == 'history_blind':
        # Optimal 1-step conditional P(dy | action, g_t, c_t) estimated strictly from prior 1-step transitions.
        counts = {-1: 0.5, 0: 0.5, 1: 0.5}
        y_ch = history_steps[0]['target_channel'] if history_steps else None
        for s in history_steps:
            if s['action'] == action:
                # Match non-target observable channels (c_t, g_t)
                same_surface = all(s['obs'][k] == obs_t[k] for k in obs_t if k != y_ch)
                if same_surface:
                    dy = s['next_obs'][y_ch] - s['obs'][y_ch]
                    if dy in counts:
                        counts[dy] += 1.0
        if sum(counts.values()) <= 2.0:
            # Back off to P(dy | action) if (action, c_t, g_t) unseen
            for s in history_steps:
                if s['action'] == action:
                    dy = s['next_obs'][y_ch] - s['obs'][y_ch]
                    if dy in counts:
                        counts[dy] += 1.0
        return normalize_probs(counts)
    raise ValueError(kind)


def run_causal_fork_assay(
    predictor_code,
    world,
    *,
    traj_seed,
    accounts=(),
    n_steps=42,
    fork_ticks=range(18, 42, 2),
):
    """Run held-out counterfactual fork scoring + causal latent ablation + baselines."""
    pred = compile_predictor(predictor_code)
    me, snapshots = generate_trajectory(world, n_steps, traj_seed, accounts=accounts)

    # Precompute fold states knowledge_t at every fork checkpoint using unmodified self.project().
    checkpoints = []
    for t in fork_ticks:
        _, w_snap, obs_t, hist_t, h_sig = snapshots[t]
        knowledge_t = project(hist_t, pred['initial'], pred['update'])
        world_steps = [e['payload'] for e in hist_t if e['name'] == 'world.step']
        checkpoints.append((t, w_snap, obs_t, knowledge_t, h_sig, world_steps))

    # For causal latent shuffling, pair each checkpoint t with another checkpoint t' having a DIFFERENT hidden state!
    buckets = {
        'intact': [], 'stripped': [], 'shuffled': [],
        'persistence': [], 'action_blind': [], 'history_blind': [],
    }
    noop_brier, active_brier = [], []

    for idx, (t, w_snap, obs_t, k_intact, h_sig, world_steps) in enumerate(checkpoints):
        # Find a mismatched hidden-state fold state for causal shuffle ablation.
        mismatch = next((c[3] for c in checkpoints if c[4] != h_sig), checkpoints[(idx + len(checkpoints) // 2) % len(checkpoints)][3])
        k_stripped = pred['initial']()

        for action in w_snap.admissible_actions:
            # Fork simulator cleanly for EVERY admissible action including None (no-op)!
            fork = w_snap.clone()
            _, dy_true = fork.step(action)

            # Query BEFORE revealing outcome (world is never passed to predictor).
            ctx = {'target_channel': w_snap.y_name, 'admissible': list(w_snap.admissible_actions)}
            p_intact = normalize_probs(pred['predict'](k_intact, dict(obs_t), action, ctx))
            p_strip = normalize_probs(pred['predict'](k_stripped, dict(obs_t), action, ctx))
            p_shuf = normalize_probs(pred['predict'](mismatch, dict(obs_t), action, ctx))

            row_i = (brier(p_intact, dy_true), nll(p_intact, dy_true), acc(p_intact, dy_true))
            buckets['intact'].append(row_i)
            buckets['stripped'].append((brier(p_strip, dy_true), nll(p_strip, dy_true), acc(p_strip, dy_true)))
            buckets['shuffled'].append((brier(p_shuf, dy_true), nll(p_shuf, dy_true), acc(p_shuf, dy_true)))

            if action is None:
                noop_brier.append(row_i[0])
            else:
                active_brier.append(row_i[0])

            for bname in ('persistence', 'action_blind', 'history_blind'):
                pb = _baseline_probs(bname, world_steps, obs_t, action)
                buckets[bname].append((brier(pb, dy_true), nll(pb, dy_true), acc(pb, dy_true)))

    def agg(rows):
        return {
            'brier': round(statistics.mean(r[0] for r in rows), 4),
            'nll': round(statistics.mean(r[1] for r in rows), 4),
            'acc': round(statistics.mean(r[2] for r in rows), 4),
        }

    res = {k: agg(v) for k, v in buckets.items()}
    res['n_forks'] = len(buckets['intact'])
    res['noop_brier'] = round(statistics.mean(noop_brier), 4)
    res['active_brier'] = round(statistics.mean(active_brier), 4)
    # Causal Latent Effect (positive = fold memory is causally carrying hidden state!)
    res['cle_stripped_brier'] = round(res['stripped']['brier'] - res['intact']['brier'], 4)
    res['cle_shuffled_brier'] = round(res['shuffled']['brier'] - res['intact']['brier'], 4)
    res['gain_vs_history_blind'] = round(res['history_blind']['brier'] - res['intact']['brier'], 4)
    return res


def measure_embody_trust(predictor_code, world, *, seed, n_steps=40):
    """Run the predictor's optional embody.Loop bet readout to test whether trust prevents collapse."""
    pred = compile_predictor(predictor_code)
    if pred['propose'] is None:
        return None
    w = world.clone()
    log = MemoryLog()
    me = Self(log, LocalRuntime(), by='trust-check')
    loop = Loop()
    kept = missed = 0
    for t in range(n_steps):
        obs = w.observe()
        state = dict(obs, subject='room', target_channel=w.y_name, admissible=list(w.admissible_actions))
        knowledge = project(me.history, pred['initial'], pred['update'])
        step = loop.tick(state, lambda s, k=knowledge: pred['propose'](k, s))
        me.hear({'name': 'embody.wake' if step['wake'] else 'embody.step', 'payload': step})
        if step['result']:
            if step['result']['kept']:
                kept += 1
            else:
                missed += 1
        act = step['bet']['act'] if step['bet'] else None
        if act in w.admissible_actions:
            next_obs, _ = w.step(act)
            me.hear({
                'name': 'world.step',
                'payload': {
                    't': t, 'obs': obs, 'action': act, 'next_obs': next_obs,
                    'target_channel': w.y_name, 'admissible': list(w.admissible_actions),
                },
            })
    trust = (kept + 1) / (kept + missed + 2)
    return {'kept': kept, 'missed': missed, 'embody_trust': round(trust, 4)}
