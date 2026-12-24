# Harness versions compared

Base: [hypothesis-harness](https://github.com/wouterbeets/hypothesis-harness) `33fc508`. The combination is [pull request 1](https://github.com/wouterbeets/hypothesis-harness/pull/1). Every version is a diff in `patches/`. `pick` is the proposed combination.

**`pick` raises the mean score on nine scripted worlds from 0.601 to 0.828 and cuts wakes from 178 to 108 per set of nine runs.**
The kernel (`embody.py`) grows from 95 to 124 lines. The gain comes from four of the nine worlds. The other five score about the same.
Harness time per step is about the same (roughly 1 ms, measured on a busy machine).

## Each change alone, and removed from the combination

Mean score over 12 fresh seeds (200 to 211), with mean wakes in brackets. `all` is every change except the last fixes; `no X` is `all` without X.

| Version | cliff | fog | tank | balance | slip | room-clumsy | odds | room | room-fast | Mean | Wakes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| base + 2 bug fixes | 0.93 (2) | 0.40 (1) | 0.36 (1) | 1.00 (30) | 0.98 (30) | 0.59 (24) | 0.90 (30) | 0.21 (30) | 0.03 (30) | 0.601 | 178 |
| **pick** | 0.93 (2) | **0.99** (2) | **0.97** (2) | 1.00 (**1**) | 0.98 (**6**) | **0.86** (12) | 0.95 (29) | **0.74** (24) | 0.03 (30) | **0.828** | **108** |
| all | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (1) | 0.98 (6) | 0.79 (18) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.820 | 115 |
| no range | 0.93 (2) | 0.40 (1) | 0.97 (2) | 1.00 (1) | 0.98 (6) | 0.79 (18) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.755 | 113 |
| no steer | 0.93 (2) | 0.99 (2) | 0.36 (1) | 1.00 (1) | 0.98 (6) | 0.79 (18) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.752 | 114 |
| no recent | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (1) | 0.98 (2) | 0.80 (18) | 0.90 (25) | 0.21 (30) | 0.03 (30) | 0.757 | 113 |
| no hold | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (30) | 0.98 (6) | 0.79 (18) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.820 | 144 |
| no surprise | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (1) | 0.98 (30) | 0.79 (18) | 0.95 (30) | 0.74 (30) | 0.03 (30) | 0.821 | 145 |
| no replay | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (1) | 0.98 (6) | 0.71 (20) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.812 | 117 |
| no retry | 0.93 (2) | 0.99 (2) | 0.97 (2) | 1.00 (1) | 0.98 (6) | 0.70 (25) | 0.95 (29) | 0.74 (24) | 0.03 (30) | 0.810 | 121 |
| surprise alone | 0.93 (2) | 0.40 (1) | 0.36 (1) | 1.00 (30) | 0.98 (2) | 0.52 (30) | 0.90 (25) | 0.21 (30) | 0.03 (30) | 0.592 | 152 |
| replay alone | 0.93 (2) | 0.40 (1) | 0.36 (1) | 1.00 (30) | 0.98 (30) | 0.75 (22) | 0.90 (30) | 0.21 (30) | 0.03 (30) | 0.618 | 176 |

Paired gain of `pick` over base, 95% bootstrap interval over 12 seeds: tank +0.61 [0.58, 0.64], fog +0.59 [0.55, 0.63], room +0.53 [0.50, 0.55], room-clumsy +0.27 [0.12, 0.45], odds +0.05 [-0.01, 0.12], the other four 0.

Round 1 (seeds 100 to 111, earlier forms of the patches) also ran these alone:

| Version alone | What happened |
|---|---|
| range | fog 0.38 to 0.99, nothing else changed |
| steer | tank 0.33 to 0.97, nothing else changed |
| recent | room 0.21 to 0.72, odds 0.86 to 0.94 |
| hold | balance keeps its score with 1 wake instead of 30 |
| patience | **Harmful.** cliff 0.93 to 0.00, room-clumsy 0.61 to 0.31. It sleeps through misses that matter |
| async, with `--live` | 0.75 against 0.74 in the one real-time world. In turn-based worlds the run is over before the mind answers (mean 0.60 to 0.22) |
| fresh | No measurable effect |

`async`, `fresh` and `patience` in its plain form are therefore not in `pick`.

## What each change is

| Patch | Change |
|---|---|
| 0-fixes | A mind's leftover children can no longer block or edit after it ends. A resumed run no longer scores the old open bet |
| range | `expect` takes `{"min": 19, "max": 21}` |
| steer | `propose` gives a fresh action on every step of a longer bet. Before, the action was sent once and then null |
| hold | Bet that something stays true at every step. Before, a bet that already held was skipped |
| recent | Scores fade: about the last five outcomes count |
| surprise | Sleep through a familiar miss, wake on one that is out of character, or when over a third of recent bets miss |
| replay | The gate replays recorded history. An edit that crashes there, or drops a state it used to handle, is rejected |
| retry | A rejected mind gets two more tries, with the reason |
| idle | A bet can be on doing nothing |
| recall | `propose(state, me)` sees its last result, last action, open bet and scores |

## With real minds

57 Claude Opus 5.6 agents (medium effort) each played the mind of one run, not told which version they had.

| Version | Runs | room: score, wakes | fog: score, wakes | cart-pole: score, wakes |
|---|---|---|---|---|
| base + fixes | 21 | 0.99, 9.8 | 0.90, 1.7 | 1.00, 1.2 |
| all, round 1 | 21 | 0.84, 2.3 | 0.99, 2.0 | 1.00, 1.2 |
| all, round 2 | 9 | 0.99, 2.7 | 0.99, 1.7 | 1.00, 1.0 |
| pick | 6 | 0.99, 2.0 | 0.95, 2.0 | 1.00, 1.5 |

The tank world (3 runs each on base and round 1) scored 0.97 on both. Cart-pole pools the plain and the motor-flip versions.

- **Scores hardly differ, because a good mind works around the harness.** The clear gain is wakes in the room world: about 10 down to 2 or 3.
- **On base, the workarounds hollow out the bets.** In all 6 cart-pole runs no bet was ever scored, and 6 of 6 fog runs had no temperature bet that could be kept or missed by the end. They bet on the step counter, or voided every success.
- **One base run failed silently** (fog, 0.48): its bets could not fail, so nothing woke the mind.
- **One round 1 run failed silently too** (room, 0.11): it gave every bet a new name, so no miss looked like a repeat. That led to the "over a third of recent bets" rule.
- **One `pick` run lost ground the same way** (fog, 0.91): a renamed bet delayed a wake by 18 steps.

## Limits

- I wrote the worlds and the scripted minds, and each world was built around a weakness I suspected. The size of the gains is not evidence about other benches.
- Settings were tuned on seeds 1 to 5 only. The final fixes were made after seeing seeds 200 to 211, but did not change any mean score there.
- The real-mind groups are small (2 to 6 runs per cell). In round 1 agents shared `/tmp`, and two of them saw another run's notes. Later rounds ran in the sandbox.
- room-fast defeats every version.
- The wake rule can still be dodged by renaming a bet.

## Still missing

Most asked for by the agents: memory that survives a promotion, several bets open at once, and scoring that rewards narrow bets over safe ones.

## Rerun

`bench/sweep.py OUT VERSIONS WORLDS SEED_FROM SEED_TO` with the trees from `bench/export.sh`, then `bench/table.py OUT`. Raw rows are in `results/`.
