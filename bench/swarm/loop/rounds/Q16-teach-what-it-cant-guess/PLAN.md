# Q16 plan: teach what the model can't guess

**Question.** In Q04 the model proposed the squat without a teacher. Here the teacher knows a fact that no general knowledge gives and that the robot's
state does not name. (1) Does one plain sentence beat the model alone? (2) Does it beat the model with its own logs?

**Worlds** (`facts.py`). All pay partial credit for the best full second near the point, not for the closest moment.

| World | Hidden fact | The obvious plan | Search | Starts from |
|---|---|---|---|---|
| knee | a knee bent past 60 degrees gives way | squat: falls | 1,920 episodes, first step 20 degrees | standing |
| rack | it rolls 30 cm away unless the hand comes in from the side | reach straight in: it rolls | 960, 10 degrees | Q04's best reach |
| handle | push it 6 cm down before pulling, or it jams | pull: jams | 960, 10 degrees or 1 cm | Q04's best reach |

Rack and handle are rules about where the hand is; nothing pushes back. Every rack reader hears "The rack is on wheels".
Both knees are bad, not only the left, because this body moves its legs alike.

**Checked before this plan.** Hand-made solutions work: knee 6 of 10, rack 16 of 30, handle 6 of 10. One unaided search each for rack and handle ended at
0 of 24, and so did one handle search told only to pull. Unaided knee searches are the `alone` arm of the plan below: 0 to 44 of 100, so that hole is not closed.

**Arms.** The same search and dice in each world. Five searches per arm, except eight for knee alone, own, told and logs.

| Arm | Gets |
|---|---|
| alone | nothing |
| own | a fresh reader, no teacher |
| logs | own, then two more fresh readers, at a quarter and at half of the episodes, who see every attempt so far and the event log of one failure |
| told | a fresh reader and one sentence |
| shown | a working motion set by hand, whole body, 3 degrees of noise (1 cm for hand moves); no reader |
| both | told and shown |
| false | a fresh reader and one false sentence |
| far | no reader: told's changes to the start, dealt out to random angles. As far from the start, but meaningless |

Sentences are in `teach.py`. Fresh Opus 5.6 readers, medium effort, who see only their note. No reading is dropped or repaired unless it can't be parsed.

**Knee came first.** Its `alone`, `own` and `told` arms run under the plan pushed earlier (`../Q04-show-and-tell/round2/PLAN.md`), with its own rule. That plan had one look at the logs; this one
has two and replaces it. When this was decided, the 8 `alone`, 5 `own` (23, 1, 0, 0, 16) and 3 `told` (33, 36, 21) results were known, and no `logs` result.

**The rule for calling it.** Successes in 100 fresh trials at the last budget. Exact permutation tests that shuffle only within a world, two-sided.
1. `told` against `own`, rack and handle together. (Knee is called by its own rule: 8 against 8, p < 0.05, 10 points.)
2. `told` against `logs`, all three worlds together.

Yes means p < 0.025 and `told` ahead by at least 10 points, averaged over the worlds. Behind by as much: the person hurts. Anything else: not shown. No runs will be added.
Everything else is reported without a verdict: each world by itself, shown, both, false, far, alone.
**What a sentence is worth:** the episodes the rival has used at its end, less those `told` needed to reach the rival's final mean.

**Guesses.** 1: yes, by a lot in handle, less in rack. 2: yes but closer; the logs show falls next to knee angles, so knee should be found, handle perhaps, rack least.
far like alone. false like own or worse. shown at least as good as told.

**Repairs after the start.** The first handle searches crashed while saving a finished result: a count was a numpy integer, which JSON can't hold. No result had been
seen. Fixed in `facts.py` (`bool(...)`) and `run.py` (a broken job no longer stops the others). Neither changes a motion or a score, and the lost searches run again from the same seeds.

Later, a runner that found its claim already cleared crashed on removing it. Fixed in `run.py`. Some searches ran twice from the same seeds; the last saved file counts.
`analyse.py` was written while 38 to 41 of the 132 searches were finished; `entry.py` and `film.py` after that.
