#!/usr/bin/env python3
# owns: tune
# when: always
# want: 0.9
# resident: jsonl
"""Refittable bottom-up evolutionary tuner (# owns: tune).

Replace PARAM_BOUNDS, score_echo(), and mutate() to fit your world.
Invariants:
- Emit versioned lease frames: {"version": t+1, "expires": t+TTL, "params": [...]}.
- Attribute credit ONLY when the world echoes back the exact applied version
  and positive sample_count (never use binary last_bet.kept as a fitness signal).
- Use aging fitness / champion retests so non-stationary drift never freezes
  the search on a stale peak.
- Never mutate on stale, incomplete, void, or unchosen echoes.
"""
import json
import math
import random
import sys

PARAM_BOUNDS = [(0.88, 1.12), (-0.17, 0.17), (-0.12, 0.12)]
TTL_TICKS = 4
WINDOW_SAMPLES = 250
FITNESS_DECAY = 0.02
MUTATION_STEP = 0.04


def clamp(params):
    return [
        max(lo, min(hi, float(v)))
        for (lo, hi), v in zip(PARAM_BOUNDS, params, strict=True)
    ]


class EvoSlot:
    def __init__(self, seed=41):
        self.rng = random.Random(seed)
        self.parent = [(lo + hi) * 0.5 for lo, hi in PARAM_BOUNDS]
        self.child = list(self.parent)
        self.best = -math.inf
        self.samples = []
        self.active_version = 0

    def mutate(self, base):
        cand = list(base)
        idx = self.rng.randrange(len(cand))
        lo, hi = PARAM_BOUNDS[idx]
        step = self.rng.choice((-1.0, 1.0)) * MUTATION_STEP * (hi - lo)
        cand[idx] += step
        return clamp(cand)

    def step(self, state):
        t = int(state.get("t", 0))
        echo = state.get("echo") or {}

        # Attribute credit only when the world echoes our active candidate.
        if (
            echo.get("applied_version") == self.active_version
            and self.active_version > 0
            and echo.get("sample_count", 0) > 0
        ):
            val = echo.get("score")
            if isinstance(val, (int, float)) and math.isfinite(val):
                self.samples.append(float(val))
                if len(self.samples) >= WINDOW_SAMPLES:
                    mean_score = sum(self.samples) / len(self.samples)
                    self.samples.clear()
                    # Aging fitness lets the parent adapt when the world drifts.
                    decayed = self.best - FITNESS_DECAY if math.isfinite(self.best) else -math.inf
                    if mean_score >= decayed:
                        self.parent = list(self.child)
                        self.best = mean_score
                    self.child = self.mutate(self.parent)
                    self.active_version = t + 1

        if self.active_version == 0:
            self.active_version = t + 1

        return {
            "version": self.active_version,
            "expires": t + TTL_TICKS,
            "params": self.child,
        }


def main():
    slot = EvoSlot()
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        state = json.loads(line)
        frame = slot.step(state)
        print(json.dumps({"want": 0.9, "acts": [frame]}), flush=True)


if __name__ == "__main__":
    main()
