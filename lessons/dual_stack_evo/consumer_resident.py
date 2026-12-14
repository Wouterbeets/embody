#!/usr/bin/env python3
# after: tune
# when: always
# want: 1.0
# fallback: safe_hold
# resident: jsonl
"""Refittable consumer reflex (# after: tune) with strict clamps & warm-repair alarm.

Invariants:
- Validate version, lease expiry (expires >= t), shape, and finiteness on EVERY tick.
- Enforce hard safety bounds locally in the consumer — never trust raw tune output.
- Fall back to NOMINAL_PARAMS on missing, expired, or malformed tune frames.
- Echo the exact applied_version back in the world act so the world can attribute
  outcomes cleanly.
- Trigger wake_mind ONLY on structural faults (schema breaks, upstream route death,
  persistent collapse) that continuous tuning cannot fix.
- At high rates (e.g. 500 Hz), mark hot motor acts `free` in your body config to
  avoid per-act event persistence stalls.
"""
import json
import math
import sys

PARAM_BOUNDS = [(0.88, 1.12), (-0.17, 0.17), (-0.12, 0.12)]
NOMINAL_PARAMS = [1.0, 0.0, 0.0]
MAX_LEASE_TICKS = 4


def resolve_tune(t, frame):
    if not isinstance(frame, dict):
        return 0, list(NOMINAL_PARAMS)
    ver = frame.get("version")
    exp = frame.get("expires")
    params = frame.get("params")
    if (
        type(ver) is int
        and type(exp) is int
        and 0 < ver <= t + 1
        and t <= exp <= t + MAX_LEASE_TICKS
        and isinstance(params, list)
        and len(params) == len(PARAM_BOUNDS)
        and all(type(x) in (int, float) and math.isfinite(x) for x in params)
    ):
        clamped = [
            max(lo, min(hi, float(v)))
            for (lo, hi), v in zip(PARAM_BOUNDS, params, strict=True)
        ]
        return ver, clamped
    return 0, list(NOMINAL_PARAMS)


def is_structural_fault(state):
    # Refit to your world: missing expected telemetry keys, dead route, etc.
    return bool(state.get("schema_broken") or state.get("route_dead"))


def main():
    woke_for_fault = False
    for line in sys.stdin:
        line = line.strip()
        if not line:
            continue
        state = json.loads(line)
        t = int(state.get("t", 0))
        version, params = resolve_tune(t, state.get("tune"))
        fault = is_structural_fault(state)

        act = {
            "applied_version": version,
            "params": params,
        }
        reply = {"want": 1.0, "acts": [act]}
        if fault and not woke_for_fault:
            woke_for_fault = True
            reply["wake_mind"] = "Structural telemetry/route fault; inspect state --raw and patch adapter"
        elif not fault:
            woke_for_fault = False
        print(json.dumps(reply), flush=True)


if __name__ == "__main__":
    main()
