#!/usr/bin/env python3
"""No-leakage prompt & locked development-transcript builder for 8 cold Qwen draws.

Design:
- 2 blocks (seeds 6101, 6102) x 2 Training Twins (twin_parity, twin_charge) x 2 arms (S, P) = 8 draws.
- ZERO physics prose, ZERO mention of hidden-state structure, parity, charge, gauge, lag, or families.
- Locked 28-step raw development transcript from a single dev world (deterministic, balanced actions).
- Verifies statically that NO forbidden hint words appear in the prompt.
"""

import json
import random
from pathlib import Path

from worlds import AlienWorld, make_vocab

SELF_PY = (Path.home() / 'self-primitives/self.py').read_text()

DEV_STEPS = 28

FORBIDDEN_HINTS = (
    'parity', 'polarity', 'charge', 'discharge', 'involution', 'idempotent',
    'toggle', 'gauge', 'distractor', 'two-state', '2-state', 'lag', 'fifo',
    'twin_parity', 'twin_charge', 'alien_lag_shift', 'pendulum',
)

TASK = '''You have one cold attempt. No tools, no retries.
Deliver ONLY pure Python source (no markdown, no shebang, no prose outside code). No I/O, no global mutable state. Import any stdlib modules you need (e.g. `import json`).

Below is a short development transcript recorded from an unfamiliar deterministic system with opaque channel names and opaque action names (`None` is no-op). You are NOT told the rules of this system — infer what matters from the transcript and from incoming events.

Write a self view fold defining three functions:
1. `initial()` -> initial fold state `memory`
2. `update(memory, event)` -> updated `memory` after folding one event.
   Relevant events have `event["name"] == "world.step"` and `event["via"] != "account"`, with `event["payload"]`:
   `{"t": int, "obs": dict, "action": str_or_None, "next_obs": dict, "target_channel": str, "admissible": list}`.
   Ignore any event whose `name` is not `"world.step"` or whose `via == "account"`.
3. `predict(memory, obs, action, ctx)` -> dict `{-1: p_neg, 0: p_zero, 1: p_pos}` giving your probability distribution over the next change `next_obs[target_channel] - obs[target_channel]` in `{-1, 0, 1}` if `action` is applied right now from `obs`, where `ctx` is `{"target_channel": str, "admissible": list}`.

Evaluation:
- Your frozen code will be folded over fresh trajectories (`project(history, initial, update)`), then queried at held-out checkpoints across EVERY admissible action (including `None` no-op) BEFORE outcomes are revealed, scored by strictly proper Brier score and log-loss.
- It will be tested BOTH on the same system AND on relabeled/changed systems where channel and action names may be rotated — so prefer discovering structure online from `update(memory, event)` rather than hardcoding literal names from the transcript.
- Keep the code clean, fast, and under 100 lines.'''

PROSE_SUBSTRATE = '''Substrate (`self`):
- `self` stores one append-only history of canonical events `{"seq": int, "by": str, "via": str, "name": str, "payload": any}`.
- A view is an incremental fold over history: `memory = initial()`, then `memory = update(memory, event)` for every prior event in order.
- Each evaluation replays history purely through `update` before calling `predict(memory, obs, action, ctx)`.
- Events from external accounts carry `via == "account"` and must never be confused with first-hand experience.'''

SOURCE_SUBSTRATE = 'Substrate (`self.py` — verbatim):\n```python\n' + SELF_PY + '```'


def build_dev_transcript(family, seed):
    """Build a locked 28-step raw transcript with deterministic balanced action coverage."""
    rng = random.Random(seed)
    vocab = make_vocab(rng)
    world = AlienWorld(family, seed=seed + 17, vocab=vocab)
    # Deterministic exploration schedule covering every action & pair early.
    act_rng = random.Random(seed + 99)
    lines = []
    obs = world.observe()
    for t in range(DEV_STEPS):
        action = act_rng.choice(world.admissible_actions)
        next_obs, _ = world.step(action)
        rec = {
            't': t,
            'obs': obs,
            'action': action,
            'next_obs': next_obs,
            'target_channel': world.y_name,
            'admissible': list(world.admissible_actions),
        }
        lines.append(json.dumps(rec))
        obs = next_obs
    return world, '\n'.join(lines)


def build_cell_prompt(arm, family, block_seed):
    """Build one no-leakage prompt for (arm in {'S','P'}, family in {'twin_parity','twin_charge'})."""
    dev_seed = block_seed * 10 + (1 if family == 'twin_parity' else 2)
    dev_world, transcript = build_dev_transcript(family, dev_seed)
    substrate = SOURCE_SUBSTRATE if arm == 'S' else PROSE_SUBSTRATE
    prompt = (
        TASK + '\n\n' + substrate + '\n\n'
        f'Locked development transcript ({DEV_STEPS} steps, opaque labels):\n'
        + transcript + '\n'
    )
    low = prompt.lower()
    for bad in FORBIDDEN_HINTS:
        assert bad not in low, f'LEAKAGE: forbidden hint {bad!r} found in prompt!'
    return dev_world, prompt


def planned_cells():
    """Return the exact 8 cold Qwen draw specs: 2 blocks x 2 twins x 2 arms."""
    cells = []
    for block_seed in (6101, 6102):
        order = [
            ('S', 'twin_parity'),
            ('P', 'twin_parity'),
            ('S', 'twin_charge'),
            ('P', 'twin_charge'),
        ]
        random.Random(block_seed).shuffle(order)
        for arm, fam in order:
            cells.append({
                'cell_id': f'{block_seed}-{arm}-{fam.split("_")[1]}',
                'block_seed': block_seed,
                'arm': arm,
                'dev_family': fam,
            })
    return cells


if __name__ == '__main__':
    for c in planned_cells():
        w, p = build_cell_prompt(c['arm'], c['dev_family'], c['block_seed'])
        print(c['cell_id'], 'vocab=', w.vocab, 'prompt_chars=', len(p))
