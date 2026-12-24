# Brief for one bench

**Goal.** Grow one body for your task that beats the best published number, using the bet loop, then find out what touch is worth.

1. `kit/setup.sh ~/fm`, then read `kit/worlds.py`, `kit/run.py` and the task's own env file (its success rule is there).
2. Work in `bench/swarm/fine-motor/TASK/` with a `body.py`. Subclass or copy from a finished neighbour if one is there.
3. Bet on things that can fail: "both pads feel the handle within 25 ticks", "the object rises with the hand". Not "time passes".
   Give each stage at least two ways to do it, so a missed bet has somewhere to go.
4. You are the mind. Run development seeds, read the wakes and a few stills of the failures, rewrite, repeat. Save each body
   that was a real step as `history/NN-what-changed.py`, so there is a code diff behind every gain. Note its dev score.
5. **Freeze, then confirm once.** `run.py --confirm` uses 3 x 50 seeds nobody has tuned on. If you change the body after
   looking at them, use new seeds (`--seeds a:b`, 4000000 and up) and say so.
6. **Touch.** Confirm four ways with the same seeds: `--eyes exact|camera`, with and without `--touch`. Give the body without touch
   an honest try of its own (finger lag, wrist force, object motion), or the comparison only shows that you wrote it for touch.
   Take out one thing at a time and say what broke.

**Build it so that others can patch it.** This is the repository's [design principle](../README.md), beside the score. For hands that means:

- One small function per reflex (nudge, wrap, squeeze, carry), with its purpose, inputs, entry and exit conditions stated.
- Real contracts on every bet: `expect` for what should happen, `void` or `until` for when to hand over, so a miss names the reflex that failed.
- Work out facts from the senses ("holding", "stopped", "door shut") in one place, apart from the motions that use them. A new sensor or a noisier one then changes one function.
- Give every tolerance a name, a unit and the range that still worked. When joints read imperfectly, water_plant fell from 60 wins of 60 to none because of one
  unnamed 0.004 rad in a "fingers stopped" check. Widening that one number brought all 60 back ([rough-joints](rough-joints/REPORT.md)).
- A learned network keeps a narrow job with a checkable result, such as finding marks in a picture, so it can be retrained without touching the rest.
- Say in `REPORT.md` what the next agent should change first, and what breaks if they do. After a patch, re-run the cases that already worked.

A body already frozen for a test stays as it is.

**Rules.** The body sees only `obs`. No `is_success`, no simulator state, no demonstrations, no edits to `embody.py` or to the task.
Reading the task's XML for sizes and joint names is fine. Report failures and errors too. A result under the published number is a result.

**Deliver** in `TASK/`: `body.py`, `history/`, the four confirm JSONs, one clip under 2 MB, and `REPORT.md` of at most a page:
scores against published, what each sensor was worth, the failures that remain, and lessons that would help another hand.
Push to `science` (rebase first, never force) and copy to `/mnt/project-files/swarm/fine-motor/TASK/`. The repository is public, so leave out names, project links and private paths.
