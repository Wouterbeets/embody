# `l0_net.py`

## Role & Problem Solved
Zero-numpy `ctypes` bridge to `librun_policy.so` for 50 Hz (`DEC = 10` ticks at 500 Hz) dense MLP RL policies (`Policy`) and motion-sequence nearest-neighbor retrieval (`Library`), plus 29-DOF body mirroring (`mirrored`).

## What Actually Worked (Keep the idea)
- **Clean binary/JSON artifact format**: `<name>_policy.json` (`dims`, `q0`, `scale`, `kp`, `kd`) + flat `float32` `<name>_policy.bin` loaded via `array.array("f")` → `ctypes` buffer without numpy import overhead.
- **Fast C kernels**: `LIB.policy(w, dims, layers, x, y)` and `LIB.nearest(rows, n, k, x, &best)` keep RL inference and trajectory lookup well inside the 2 ms budget.
- **Compact `Library` layout**: rows of `(cost_to_go, weighted_features[k])` spaced 20 ms apart with `start` offsets and `last` terminal-row `frozenset`, making rollout advancement an O(1) `row + 1` check.
- **29-DOF mirror table**: negates `(1, 2, 5, 7, 8, 11, 12, 13, 16, 17, 19, 21, 23, 24, 26, 28)` across the 29 non-hand joints.

## What Was Hacky / Broken (Do NOT repeat)
- Eagerly `dlopen`s `librun_policy.so` at import time — breaks offline tooling when the `.so` isn't built yet.
- Duplicates 29-DOF mirror table and hardcoded hand gains `(1.5, 0.15) * 14`.
- **Stateful aliasing traps**: `Policy.__call__` returned a shared mutable ctypes buffer overwritten on the next call; `Library.cost(row)` implicitly reused `self.x` from the prior `nearest()` call.
- `Library.frame(row)` divided by `weights[i]` with no zero guard; O(N) scans in `begin()`/`name()`.

## Refactor Target
Keep the lightweight C `Policy` + `Library` runtime (compiled cleanly from C source) with lazy `.so` loading, explicit feature input to `cost()`, copy-safe outputs, and shared mirror/gain tables from `robot_core.py`.
