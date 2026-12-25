# Do notes compound? Enough bodies to know

**Yes, notes help, and better notes helped more.** Fresh minds with Q03's second notes built bodies that average 0.81 on 72 fresh trials. Minds with nothing average 0.55. Every body with notes beat every body without
(8 against 8, p = 0.0002). That is the verdict by the [rule](PLAN.md) written before the first body was grown; Q03's own 4 + 4 don't count in it.

**The third notes went further: 0.93**, against 0.82 for the second notes on the same new trials (4 against 8 bodies, p = 0.03, a look and not a verdict). Two of the four bodies grown from that prose alone (0.977 and 0.966) score above the champion (0.957).

**Passing on code as well still wins, at 0.98**, in half the time.

| Arm | Bodies, best first | Median | Mean | Falls per trial | Slide | First practice trial at 0.8 | Tokens | Minutes |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| cold: interface only | 0.67, 0.62, 0.62, 0.59, 0.55, 0.54, 0.52, 0.33 | 0.566 | 0.553 | 1.29 | 0.18 | never (6 of 8) | 268k | 20 |
| notes: Q03's second notes | 0.92, 0.90, 0.88, 0.81, 0.78, 0.77, 0.74, 0.70 | 0.793 | 0.812 | 0.09 | 0.16 | 20 | 281k | 19 |
| patch: the same notes and code | 0.99, 0.99, 0.99, 0.98, 0.98, 0.98, 0.97, 0.96 | 0.982 | 0.979 | 0.07 | 0.23 | 1 | 119k | 11 |
| *champion* | | | *0.959* | *0.04* | *0.42* | | | |
| **second draw of 72 trials** | | | | | | | | |
| third notes | 0.98, 0.97, 0.94, 0.83 | 0.953 | 0.929 | 0.15 | 0.22 | 12 | 277k | 17 |
| notes, the same 8 bodies | 0.92, 0.91, 0.87, 0.81, 0.78, 0.77, 0.77, 0.70 | 0.793 | 0.816 | 0.10 | 0.16 | | | |
| *champion* | | | *0.957* | *0.06* | *0.42* | | | |

Tokens, minutes and first trial at 0.8 are medians per mind. No body broke a ceiling. Per family: [main](results/main-tables.md), [third notes](results/third-tables.md).

| Comparison | Gap | 95% interval | Exact p |
|---|---:|---:|---:|
| **notes against cold (main test)** | **+0.259** | **+0.164 to +0.359** | **0.0002** |
| patch against notes | +0.168 | +0.108 to +0.230 | 0.0002 |
| with Q03's 4 + 4 as a separate block | +0.207 | | 0.0001 |
| third notes against second notes | +0.113 | +0.011 to +0.213 | 0.032 |

## How big is the gap really?

Less sure than its direction. **This round's cold bodies are worse than Q03's.** I replayed Q03's bodies on the same 72 trials, after the verdict: its 8 cold bodies average 0.70, this round's 0.55 (p = 0.004). Its second-notes bodies average 0.79, this
round's 0.81. This round's notes bodies still beat Q03's cold ones, by 0.11 (p = 0.016). So a fair range is **0.11 to 0.26**. I don't know why cold minds did worse. Sliding is not the reason: Q03's cold bodies don't slide. The builders were told another score and two
ceilings, and all 60 trials took longer; or it is chance.

Not the reason either: the limit on usage. It cut off 6 of 30 minds (4 cold, 2 with notes), which were replaced unscored. In their last practice trials the four cold ones were no better than the eight that count, except one that was about as good as the best.

## Is it copying?

- **Not of code.** Bodies from the second notes share 17% of their 8-token runs with each other (median), cold bodies 15%, patched bodies 97%. Bodies from the third notes share 21% with each other and 16% with the body the notes describe.
- **But of design, yes.** All four third-notes bodies are the described walker: whole-body solve, capture-point steps, pelvis at 0.80 to 0.82 m, 0.25 to 0.29 s per step. The third notes state its working numbers and rough weights, so they are close to a blueprint in words. What compounds here is a design that gets more exact, not
  a stream of new ideas.
- Builders with notes still disagreed with them, and rightly: they changed the stance width, the pelvis height, the learned forward offset and the friction.

## What the builders said about the notes

| | Second notes (16 minds) | Third notes (4 minds) |
|---|---|---|
| Used most | both telemetry layouts, the families, tilt repair, the model-based walker, trials are deterministic | the solver design, the twisting-foot card, telemetry, launch and pace |
| Wrong | "above 1.2 m/s the boosted knee saturates" (it walks 2 m/s); "0.12 Nm per N, a tight cap fails" (four needed 0.055 to 0.07); "sideways pushes do the damage" (pushes from behind, at speed) | forward offset limits; 0.20 m stance; pelvis 0.79 m; friction 0.6; weak knee 3 cm taller; the weights have no units |
| Useless | phase-driven gait, frame rotation, all but one of the inherited cards | the ice card |

## Method

30 Opus 5.6 minds at medium effort for the first 24 bodies, 4 for the third notes, 60 trials and 40 minutes each, on two machines with the arms mixed. Opened files were recorded, and no line shows a builder in another's folder, the world's code or this round's files. **The record had a gap, found after this report was first published:** it covered the builders' folders, the pinned copy of the repository and the scratch and shared folders, but not a second clone in `/home`, next to which their shells started. A look in there would have left no line. Nothing suggests one: cold bodies share 7 to 17% of their code with the bodies made from the old champion, less than with each other (15%, up to 25%). It can't be ruled out. Q33's recorder covers all of `/home`. Two builders on one machine used the same
name for a scratch file; each wrote its own before running it. Seven of 24 entries contain a last edit that never ran a real trial. Deviations are listed at the end of [PLAN.md](PLAN.md).

## Next

1. **`candidate/` (patch-5)** scores 0.993 over both draws, the champion 0.958: +0.035 on 144 trials, with less sliding (0.25 against 0.42) and as few falls. It just clears the track's minimum gain of 0.03, but the track is nearly full. Its worth is on a harder one.
2. **Give notes and code together** when the aim is the best body. Use notes alone for a new robot or when the code should be dropped.
3. **The open question is transfer:** these notes describe one robot in one world. Whether they help on a changed robot, or with troubles they don't mention, is untested.
