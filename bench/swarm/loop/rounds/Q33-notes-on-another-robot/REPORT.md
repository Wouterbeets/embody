# Q33: the notes still help on another robot

**Notes written about one robot help a lot on a different one: 0.80 against 0.50 with nothing** (8 bodies each, 72 fresh trials per body, p = 0.0002, rule fixed before the first body). The gap is +0.30, 95% interval +0.20 to +0.40. For comparison, on their own robot these third notes gave 0.93 (4 bodies) and bodies with nothing 0.55; that world was easier.
The last part, notes meant to travel tried on a third robot, was **not run**: the project was stopped. Everything for it is ready (see Next).

| Arm, 8 bodies each | Mean | Median | Lowest to highest | Falls per trial | First practice trial at 0.8 | Tokens | Minutes |
|---|---:|---:|---|---:|---:|---:|---:|
| cold: Opus, interface only | 0.500 | 0.523 | 0.32 to 0.64 | 0.91 | never | 303k | 17 |
| notes: Opus, Q21's third notes | 0.803 | 0.788 | 0.68 to 0.95 | 0.30 | 18th | 324k | 20 |
| code: Opus, notes and Q21's best body | 0.885 | 0.902 | 0.74 to 0.95 | 0.35 | 2nd or 3rd | 234k | 14 |
| small: Haiku, the notes | 0.006 | 0.005 | 0.00 to 0.02 | 9.1 | never | 162k | 12 |

First trial, tokens and minutes are medians. No body broke a ceiling. Every body: [second-table.md](results/second-table.md).

## The three answers

1. **Do the notes help on another robot? Yes.** Every notes body beat every cold body.
2. **Does old code help or mislead there? Not shown:** code led by 0.08 over notes alone (95% interval -0.003 to +0.17, p = 0.059). It didn't mislead. The old body itself scores 0.00 on this robot, and 0.78 with its numbers corrected by hand; seven of eight builders got further than that, with 60 practice trials.
   Code did save work: the first 0.8 came at the second or third practice trial, not the 18th.
3. **Do good notes replace a stronger mind? No.** None of the eight Haiku bodies walks. The notes say to solve the whole body at every tick; all eight tuned joints by hand instead. They stopped with time left (median 12 of 40 minutes). There was no Haiku arm without notes, so what notes do for a small mind is open.

## The other robot

35% heavier, thighs 20% longer, shins 10% shorter, feet a third shorter, weaker ankles, joints listed in another order, motors and senses each 2 to 8 ms late, real ice. The minds got its true numbers and were told that notes and code came from another robot, not what differed. Details in [PLAN.md](PLAN.md).

## Which notes held

My count from the reports of the 16 Opus builders who had the notes ([all reports](results/reports), half of them shortened):

| Note | On the new robot |
|---|---|
| Solve the whole body at every tick, limits inside; balance by capture point from angular momentum | held for all 16, and all 16 built it |
| The standing foot's twist is the speed limit; legs collide; tilt-jump repair; weak-knee estimate; new message layouts | held |
| Walk with the pelvis at 0.80 m | **wrong** for 8: the ankle hits its stop. No note mentioned joint limits, which several called the most important thing |
| Ice has no effect, run one trial | **wrong** for 9: it was their weakest trouble (0.71 to 0.73) |
| The ceilings are far away | **wrong** for 7: effort came close to 0.20 |
| With a weak knee walk 3 cm taller and hardly slower | **wrong** for 8 |
| Speed setting 2.4 to 2.5; twist limit 0.055 to 0.07 | **wrong** for 5 and 4 |

So **the ideas travelled and the numbers didn't.** The wrong heights follow from geometry: the lowest pelvis height that keeps the ankle off its stop comes out near 0.80 m for the old robot and 0.86 m for the new one. [notes-4-draft.md](notes-4-draft.md) turns this and the other numbers into rules and ratios. **Nobody has built from that draft yet.**

The notes are no copy of the code: notes bodies share 17% of their code with the old body, code bodies 94% ([alike.md](results/alike.md)).

## How far to trust this

- One other robot, in simulation. It keeps the same joints, the same six troubles and the same two message layouts, so the notes on those carried over word for word.
- The 32 bodies come from two machines, half of each arm on each. No mind was cut off. Every opened file in `/home` and `/srv` was recorded, and no line shows a builder in another's folder, the world's code or this round's files. In two waves two builders used the same scratch name; the lines show no reading.
- Six of 32 entries contain a last edit that never ran a real trial. small-2 crashed on 12 trials when the message layout changed.
- The hand-corrected body had three settings tried, not a real search.

## Next

1. **Notes that travel** (not started): 8 bodies from the third notes against 8 from the fourth on the third robot. It is defined (`third`) and walks in a check (0.90, 12 practice trials). To run it, add two arms to `ARMS` in `grow.py`, named `again` (third notes) and `travel` (fourth notes) because `settle.py third` expects those names, write the start into PLAN.md, and follow [RUN.md](RUN.md).
2. **A small mind with code**, or with a ready solver to call: notes alone don't get it to build one.
3. **Best bodies on this robot:** [code-2](bodies/code-2) (0.952) and, built without any old code, [notes-3](bodies/notes-3) (0.949).

**Reproduce:** [RUN.md](RUN.md); `settle.py second results/second-part0.jsonl results/second-part1.jsonl` prints the tables. Raw logs of all 2,376 scoring trials are in the project's shared folder.
