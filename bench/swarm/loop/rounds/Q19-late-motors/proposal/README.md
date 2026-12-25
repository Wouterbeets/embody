# Proposal for the next version of robo12: a family without delay

**A proposal, not a change.** Version 4 is open and keeps its rules. This is for version 5.

**Why.** Version 4 draws delays of 4 to 16 ms, so a body may count on a delay always being there, and nothing in the track says so.
One of Q19's searches found exactly that body (`found/B.json`): it predicts over a fixed 5 + 5 ms.

| Kit, seeds 7000 to 7003 | With delays, shoves | `no_delay` |
|---|---|---|
| Q19's B, fixed guess | 0.72, no falls | 0.44, 1.75 falls per trial |

On seeds 7000 and 7001 three bodies that should pass do: Q22's untuned planner 0.75, the same with the ear 0.77, Q19's candidate 0.84, none with a fall.
Four and two trials are few, but the fast loop said the same of B on 48 trials: 0.58 with drawn delays, 0.16 without any.

**What.** A seventh family, `no_delay`: motors that follow at once, senses that are not late, and version 3's three shoves, because a body that
only just stands falls then. `no-delay.patch` holds it: 6 lines in `play.py`, one name in the track file. The other six families stay the same; checked on one ice trial.

**What it costs.** 20 more trials per scoring (a sixth more time). The mean goes over seven families, so scores can't be laid beside version 4's: every body must be scored again.

**What catches what.** The rule that no family may lose more than 0.05 does the work. The mean alone wouldn't: B would lose only a seventh of its drop.

**Before switching it on.** Copy the kit to version 5 instead of patching version 4, add a test that `no_delay` draws (0, 0), and score the champion of the day.

**Not proposed.** A family at 20 ms. It would tell bodies apart far better than `no_delay` does (see `planner/README.md`), but of the measured robots
in PLAN.md only Minitaur, when it closes its loop through its main computer, goes past 16 ms (15 to 19). If a harder version 5 is wanted, this is the way.
A body can already be scored there by hand: `play.py BODY FAMILY SEED LOG 10 5`.
