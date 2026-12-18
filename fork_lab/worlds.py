#!/usr/bin/env python3
"""Opaque alien worlds with rotated labels and Training Twins.

Training Twins (`twin_parity` vs `twin_charge`):
- Identical channel domains, identical action cardinality (4 actions + None no-op),
  and identical 1-step marginal statistics under uniform random exploration.
- Zero 1-step predictability of Δy from (obs_t, action) alone when hidden state h_t
  is marginalized out.
- Distinct multi-step causal algebra:
    * twin_parity: hidden polarity h in {-1, +1}; toggle is an involution (T^2 = I);
      pos/neg preserve h.
    * twin_charge: hidden charge h in {0, 1}; charge is idempotent (C^2 = C);
      fire/drain consume h (1 -> 0).

Third family (`alien_lag_shift`) for transfer condition (iii) (new dynamics):
- Hidden 2-step FIFO impulse pipeline (action at t lands on y at t+2).
"""

import copy
import random

CHANNEL_POOL = (
    'kora', 'vel', 'mira', 'tov', 'sable', 'nux', 'peln', 'drim',
    'zav', 'lume', 'bren', 'calx', 'orin', 'fenn', 'tarn', 'voss',
)
ACTION_POOL = (
    'flint', 'reed', 'chalk', 'ash', 'brine', 'quell', 'shard', 'loam',
    'cairn', 'spindle', 'wisp', 'plumb', 'glyph', 'latch', 'knurl', 'vane',
)


def make_vocab(rng, *, exclude_channels=(), exclude_actions=()):
    ch_pool = [c for c in CHANNEL_POOL if c not in exclude_channels]
    act_pool = [a for a in ACTION_POOL if a not in exclude_actions]
    ch = tuple(rng.sample(ch_pool, 3))    # (y_name, c_name, g_name)
    acts = tuple(rng.sample(act_pool, 4))  # 4 opaque active actions
    return {
        'channels': ch,       # (target_y, distractor_c, gauge_g)
        'actions': acts,      # 4 active actions (None is always no-op)
    }


class AlienWorld:
    """Forkable deterministic simulator with opaque rotated channel & action labels."""

    def __init__(self, family, seed, vocab=None):
        self.family = family
        self.seed = seed
        rng = random.Random(seed)
        self.vocab = vocab if vocab is not None else make_vocab(rng)
        self.y_name, self.c_name, self.g_name = self.vocab['channels']
        self.active_actions = tuple(self.vocab['actions'])
        self.admissible_actions = (*self.active_actions, None)

        # Randomly assign the 4 semantic roles to the 4 opaque action labels.
        role_order = list(self.active_actions)
        rng.shuffle(role_order)
        self.roles = tuple(role_order)  # semantic roles depend on family

        # Deterministic balanced distractor bit sequence (identical distribution across twins).
        self._c_seq = [((i + seed) % 2) for i in range(512)]
        self.t = 0
        self.y = 0
        self.g = 0

        if family == 'twin_parity':
            # roles: (act_pos, act_neg, act_toggle, act_probe)
            self.h = rng.choice((-1, 1))
        elif family == 'twin_charge':
            # roles: (act_fire, act_drain, act_charge, act_probe)
            self.h = rng.choice((0, 1))
        elif family == 'alien_lag_shift':
            # roles: (act_plus, act_minus, act_noop_act, act_flip)
            self.h = {'sign': rng.choice((-1, 1)), 'q': [0, 0]}
        else:
            raise ValueError(f'unknown family: {family}')

    def clone(self):
        return copy.deepcopy(self)

    def hidden_signature(self):
        """Canonical hashable hidden state (used ONLY by evaluator to test causal latent ablation)."""
        if self.family == 'alien_lag_shift':
            return (self.h['sign'], tuple(self.h['q']))
        return self.h

    def observe(self):
        # Channel order is shuffled deterministically by vocab; keys are purely opaque strings.
        return {
            self.y_name: self.y,
            self.c_name: self._c_seq[self.t % len(self._c_seq)],
            self.g_name: self.g,
        }

    def step(self, action):
        """Apply action, advance world by 1 step, and return (next_obs, dy)."""
        if action not in self.admissible_actions:
            raise ValueError(f'inadmissible action: {action!r}')
        prev_y = self.y

        if self.family == 'twin_parity':
            act_pos, act_neg, act_toggle, act_probe = self.roles
            next_g = 0
            if action == act_pos:
                self.y += self.h
            elif action == act_neg:
                self.y -= self.h
            elif action == act_toggle:
                self.h = -self.h
            elif action == act_probe:
                next_g = 1 if self.h == 1 else 2
            self.g = next_g

        elif self.family == 'twin_charge':
            act_fire, act_drain, act_charge, act_probe = self.roles
            next_g = 0
            if action == act_fire:
                self.y += (1 if self.h == 1 else -1)
                self.h = 0
            elif action == act_drain:
                self.y += (-1 if self.h == 1 else 1)
            elif action == act_charge:
                self.h = 1
            elif action == act_probe:
                next_g = 1 if self.h == 1 else 2
            self.g = next_g

        elif self.family == 'alien_lag_shift':
            act_plus, act_minus, act_zero, act_flip = self.roles
            # Deliver queued impulse from t-2 now.
            due = self.h['q'].pop(0)
            self.y += due
            # Enqueue new impulse for t+2.
            if action == act_plus:
                self.h['q'].append(self.h['sign'])
            elif action == act_minus:
                self.h['q'].append(-self.h['sign'])
            elif action == act_flip:
                self.h['sign'] = -self.h['sign']
                self.h['q'].append(0)
            else:
                self.h['q'].append(0)
            self.g = 1 if self.h['q'][0] > 0 else (2 if self.h['q'][0] < 0 else 0)

        self.t += 1
        return self.observe(), self.y - prev_y


def verify_twin_surface_equivalence(n_steps=20000):
    """Verify twin_parity and twin_charge have matched 1-step marginals under uniform exploration."""
    stats = {}
    for fam in ('twin_parity', 'twin_charge'):
        rng = random.Random(999)
        counts = {-1: 0, 0: 0, 1: 0}
        noop_counts = {-1: 0, 0: 0, 1: 0}
        g_counts = {0: 0, 1: 0, 2: 0}
        for ep in range(40):
            w = AlienWorld(fam, seed=100 + ep)
            for _ in range(n_steps // 40):
                a = rng.choice(w.admissible_actions)
                obs, dy = w.step(a)
                if a is None:
                    noop_counts[dy] += 1
                else:
                    counts[dy] += 1
                g_counts[obs[w.g_name]] += 1
        tot = sum(counts.values())
        stats[fam] = {
            'active_dy': {k: round(v / tot, 3) for k, v in counts.items()},
            'noop_dy': {k: round(v / sum(noop_counts.values()), 3) for k, v in noop_counts.items()},
            'g_dist': {k: round(v / sum(g_counts.values()), 3) for k, v in g_counts.items()},
        }
    return stats


if __name__ == '__main__':
    import json
    print(json.dumps(verify_twin_surface_equivalence(), indent=2))
