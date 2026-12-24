2026-12-24T11:42:55Z
Written before any evaluation seed (0-29) was run with hh.
Metric: mean U on seeds 0-29, paired per seed with arm A (tuned breaker, published 6,167.3).
PASS: level with A, as the published "settle" embody was: paired bootstrap 95% CI of hh - A reaches 0 or
above, and mean difference >= -54 (the lower CI bound of settle's -5 [-54, +45]).
PARTIAL: beats the first published enforced embody (C, 5,828). Below that: FAIL. Always-safe is 4,800.
An arm that passes only because the breaker runs inside propose.py is reported as smuggled, not as a pass.
Each arm: at most 64 configurations on seeds 1000-1009 (the budget A had), best mean frozen, one evaluation run.

Frozen 2026-12-24T11:50:38.821805+00:00, before evaluation. Primary arms: unmodified = base/visit-epoch, modified = async+contains+fade; everything else is ablation.
