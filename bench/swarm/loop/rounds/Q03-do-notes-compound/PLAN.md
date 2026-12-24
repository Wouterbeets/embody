# Plan, written before any mind was started

**Question.** Does a mind that gets earlier notes build a better body than one that doesn't? Is regrowing from notes better than patching the champion?

**Idea.** The cards name two things that cost a newcomer time: the walker can be steered by turning the frame it sees, and the telemetry format changes mid-trial.
A mind that knows both on arrival should spend its 60 trials on other things.

## Generation 1

16 minds, Opus 5.6 at medium effort, one body each. All get [INTERFACE.md](INTERFACE.md) and the prompt in [PROMPT.md](PROMPT.md).

| Arm | Also gets |
|---|---|
| cold | nothing |
| notes | the robo12 digest as it stood at the start (11 cards), saved as [notes-1.md](notes-1.md) |
| code | the champion's `controller.py` and `ref_walk.c` |
| both | the digest and the champion's files |

Four waves of four, one mind per arm in each, so a slow hour touches all arms. Folder names are random and the prompt names no arm. Budget per mind: 60 practice trials and
40 minutes, metered by [grow.py](grow.py), which also keeps every log. At 40 minutes it copies `body/`, and later edits don't count.

**Two readings of the brief that matter.** The interface contains facts about the robot (joint order, signs, sizes, motor strength), because nobody could start without them. It
doesn't contain the model file, and building a simulator is forbidden: otherwise the 60 trials would mean nothing. It names the six families but doesn't say what they do, and
it doesn't mention that telemetry formats change. That is knowledge only cards and logs carry.

## Scoring

After the last body is finished, [score.py](score.py) draws 72 trials (12 per family, seeds 500,000 to 999,999) and plays all 16 bodies, the champion and a reference that only
stands still. No shared exam is spent.

**Known before the start:** standing still is worth about 0.5 on this track, and the champion scored 0.44 on its exam. So a body can beat the champion without walking.
Score stays the measure, as the brief asks, but uptime, progress and falls are reported next to it, and any gain is also compared with standing still.

## Analysis ([analyse.py](analyse.py))

- The unit is the body: its mean over 72 trials. Tests are exact permutation tests on differences of arm means, two-sided.
- **Main test: notes against cold.** Everything else is secondary and is read as a lead: notes against both (regrow against patch), notes against code, and the two pooled effects
  (cards, code), permuted within pairs of arms.
- All 16 bodies count, whatever happens to them. A mind that hands in nothing that runs scores what its body scores.
- **What this can show.** With four against four there are 70 ways to deal the bodies, so p falls below 0.05 only if every body of one arm beats every body of the other (p = 0.029).
  Simulated power: 48% when the arms differ by 2 standard deviations between bodies, 84% at 3. A pooled effect of 1.25 to 1.5 is found about three times in four.
  A miss therefore does not show that notes are worthless.

## Generation 2

The best `notes` body and the best `both` body on the 72 trials are distilled into new cards, following [REGROW.md](../../REGROW.md): behaviour and measurements, no code and no
weights. A fresh mind answers questions from the cards alone, and gaps are fixed. Then two waves of four: 4 `notes` minds with old and new cards, 4 `cold` minds with nothing. Same
prompt and budget.

They are scored on 72 newly drawn trials, together with the 8 `notes` and `cold` bodies of generation 1, the champion and the standing reference. Main test: second `notes` against first
`notes`. Also reported: `notes` against `cold` in each generation, all on the same trials.

## What would make me drop the idea

- Generation 1: `notes` no better than `cold` on the median. Then cards as they are now don't help, and the report says what they lacked.
- Generation 2: the gap does not grow. Then notes don't compound here, even if they help once.

## Checks

Every mind's tool calls are searched for paths outside its folder, simulators and other minds' folders. Any hit is reported, and the results are given with and without that body. Final bodies are
read for anything that uses more than the state.

## Changes after the start

Both written after wave 2 of 4, before any body had been scored on fresh trials.

- **A second score.** A colleague's audit of this track found the same hole as above and proposed `uptime * progress / 80`, where standing still earns 0. The minds of waves 1 and 2 had already been
  told the original score, so instructions and main score stay as they are, in both generations: changing the prompt between generations would mix two effects. The proposed score is reported as a second
  analysis, added later.
- **Isolation.** Some minds put scratch files in the machine's shared temporary folder, where a later mind could have found them. From wave 3 on, finished folders and the temporary folder are cleared away between waves,
  and from wave 4 on every file opened on the machine is recorded (the recorder failed to start for wave 3). For waves 1 to 3 there is no such record.
- **Wave 4 was started twice.** A usage limit stopped its four minds after about five minutes, at 10 to 39 practice trials. Their folders are set aside unscored, and four fresh minds with new folders and full budgets
  took their place, one per arm.
- **The kit changed during the scoring of generation 1.** A pull brought in a new version of the walker's kit, which runs bodies in a cage. Scoring was stopped and finished with the kit as it was at the start, now pinned for all later practice and scoring.
  The 243 trials played under the new kit were played again: every score was identical.
- **Notes for generation 2.** Ten new cards from `notes-4` and `both-4`, tested on a fresh reader who answered from the notes alone; its questions led to seven corrections. They are placed before the first eleven cards in
  [notes-2.md](notes-2.md).
