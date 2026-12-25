# Plan, written before any mind was started

**Question.** Do notes that earlier builders wrote make the next builder's body better? [Q03](../Q03-do-notes-compound/REPORT.md) had 4 bodies per arm: the second notes led by 0.06 on its own score (p = 0.17) and by
0.10 on the score that needs walking (p = 0.26). That is a lean, not an answer.

**Arms**, 8 new bodies each, one fresh Opus 5.6 mind at medium effort per body, 60 practice trials and 40 minutes:

| Arm | Gets, besides [INTERFACE.md](INTERFACE.md) |
|---|---|
| cold | nothing |
| notes | Q03's [second notes](../Q03-do-notes-compound/notes-2.md), word for word |
| patch | the same notes and the code of Q03's [best body](../Q03-do-notes-compound/candidate) |

## The rule

1. **Only the 16 new bodies of cold and notes decide.** Q03's 4 + 4 don't count: their scores have been seen, they are why this round exists, and their builders were told another score.
2. **Measure:** a body's mean score on 72 trials (12 per family) of `robo12-v3`, the same for all, drawn after the last body is finished.
3. **Test:** difference of arm means, exact permutation over all 12,870 ways to deal 16 bodies, two-sided.
4. **Verdict:**
   - p < 0.05 and notes higher: **notes help.**
   - p < 0.05 and notes lower: **notes hurt.**
   - otherwise: **not shown**, reported with the 95% interval of the gap. If that whole interval lies within 0.05 of zero, notes make no difference that matters. If not, the answer stays open, and the report says so.
5. **No more bodies after the scores are seen.** Whatever comes out stands as this round's answer. A later round starts its own count.
6. Every body counts, also one that doesn't run or breaks a ceiling. A mind that is cut off by something it didn't do (usage limit, machine failure) before it finished is replaced by a fresh one of the same arm, unscored, and reported.

**What this can find.** With spreads between bodies as in Q03 (0.08 cold, 0.13 notes), simulated: a gap of 0.20 is found 93% of the time, 0.15 72%, 0.10 42%, 0.05 13%. So "not shown" would not mean "no effect".

**Second looks, never the verdict:** patch against notes and against cold; notes against cold with Q03's 4 + 4 as a separate block, rescored as uptime times progress (Q03 did not measure sliding); falls, slide, effort, ceilings
broken; practice trials until the first score of 0.8 (61 if never); tokens and minutes; the notes the builders say they used or found wrong.

## What differs from Q03

- The score is version 3 of the track, and the builders are told it: standing still earns nothing, sliding faster than 0.8 m/s doesn't pay, slide above 0.48 or effort above 0.20 gets a body refused. The practice tool prints all three.
- Bodies run in the kit's cage. The interface gives its limit on thinking time.
- The prompt adds "inside both ceilings" and, for arms with notes, a last request to say which notes were used or wrong. It is asked for at the end of the answer, but builders read it at the start, so it may make them lean on the notes a little more.
- Two machines grow half of the bodies each, 4 per arm, always arms mixed: three waves of cold + notes + patch + one more of each arm in turn. Every file opened is recorded from the first wave on. Each machine then plays half of the
  scoring trials with every body, so a difference between machines touches all bodies alike.

## How alike are the bodies?

If the notes are code in prose, notes bodies will be copies of one another. For every pair of bodies: the share of 8-token runs of code (comments and names of variables removed) that the smaller body shares with the other. Reported
within and between arms and against Q03's best body, which the notes were partly written from. Also per body: kind of gait, step time, pelvis height, speed. Whether the bodies resemble each other doesn't change the verdict, only what it means.

## The third notes

After the verdict is written down, the two best bodies of any arm are distilled into new cards, following [REGROW.md](../../REGROW.md): behaviour and measurements, no code. Fact sheets come from practice logs. Then one wave of 4 fresh minds
gets the third notes. They are scored on 72 newly drawn trials together with the 8 notes bodies, the two source bodies and the champion. Test: third notes against notes, 495 ways to deal 4 and 8. This is a look, not a verdict: 4 bodies show only
large gaps.

## Changes after the start

- **Machine A ran waves of cold + notes + patch** after its first one, because a usage limit cut off one of the first four minds. In all, 6 of 30 minds were cut off by the limit before they answered (4 cold and 2 notes, no patch: patch minds finish soonest). They are unscored and were replaced
  by fresh ones, as rule 6 says.
- **Transcripts were not available** on these machines, so the first half of `audit.py` found nothing. Isolation rests on the record of opened files. Tokens, calls and minutes come from the harness's own counts.
- **Q03's 12 cold and notes bodies are replayed on this round's 72 trials** (`results/q03-again.json`). Added after the verdict, to see whether Q03's bodies differ from these or only their score did.
- **Third notes.** The two best bodies are patch-5 and patch-1. A fresh reader answered from the notes alone and named the gaps; signs, frames, the reference path, rough weights and the ceilings were added. These notes describe the design much more closely than the second ones: read a gain
  together with how alike the new bodies are to the old.
