# Does touch itself help on thin objects? Written before any of these kitchens was played

**Question.** The grasp with touch against the same grasp without it, on thin objects only.

- **Kitchens:** seeds 500-563, 64 in all, 90 simulated seconds each. The target is by turns a banana (34 mm thick), a carrot (28 mm), a cucumber (40 mm) and a snack bar (35 mm wide, 24 mm high), 16 of each. Sizes were written down once and no robot had met the last three.
- **Arms, same kitchens:**
  - `touch`: grasp.py with the cells.
  - `blind`: grasp.py without them. This is the comparison that was asked for.
  - `trust`: `blind` minus its faulty rule for an empty hand. That rule makes it put down bananas it is holding ([WHY.md](runs/thin-500-563/WHY.md)), so beating `blind` alone would not show that touch helps.
- **Main number:** *carried*: finished, and over 3 cm above its place when it crossed the rim. Exact two-sided sign test on the kitchens that differ.
- **The call:** "touch helps on thin objects" only if `touch` beats **both** `blind` and `trust` at p < 0.05. If it beats only `blind`: the gain is the faulty rule, and touch itself is not shown to help. Otherwise: not shown.
- **Also reported, not part of the call:** each kind of object, finished, first tries, falls, highest force.
- **Every run counts,** none is repeated for its result. A run that crashes before its receipt is run again once and named. No kitchens are added afterwards.
- **Frozen:** grasp.py c800704c8bd42be9 (unchanged since the first confirmation), bench.py fec60d3a8d11ca19, bench_thin.py 86e3c4c18e161ad0, score_thin.py 03f41920eb554e3e. World: plain_kitchen.py a9a466411c147813, g1_senses.py a70f41e1b4806d78. MuJoCo 3.3.1.
- **Seen before this:** `trust` was written once and tried on 4 bananas (seeds 0, 4, 8, 12): 3 carried. `blind` carried 0 and `touch` 7 of the 8 bananas in the earlier runs. The new objects were only checked to lie still.
