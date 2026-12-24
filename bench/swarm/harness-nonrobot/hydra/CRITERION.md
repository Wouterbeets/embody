Written before any hh run on the evaluation seeds (101-105). Constants frozen in reflexes/ and diffs/.
PASS (primary): Tier 1, 128 organs, mean score over 101-105 >= cut + 0.25, the bench's own `wall_proven` rule.
cut re-run here = 0.3955, so the bar is 0.6455. Reported alongside, not required: es_spsa 0.8615, swarm 0.9074.
Choice-rule question: the same bar, on reflexes where the ledger really has to choose (grid, gridnear, family).
pair_self / spsa offer one id per niche, so a pass there says nothing about the ledger.
Variant constants were chosen by mean dev score (31/47/59, 64 organs) over grid, gridnear, family:
recency KEEP=.6; forget HALF=32; recency-forget HALF=128 KEEP=.4; ledger has the published cut constants.
Thu Dec 24 12:04:38 UTC 2026
