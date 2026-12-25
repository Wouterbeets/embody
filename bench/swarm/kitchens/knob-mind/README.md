# A missed bet teaches the kitchen body round knobs

The frozen champion could not open a drawer with a small round knob. Here it runs on the hypothesis harness (main 5443542) with one bet, "this task is held within 60 simulated seconds". When the bet is missed, the world stops and a live Claude (Opus 5.6, medium effort) is woken to change the body.

**Two wakes were enough.** Both came in the first practice kitchen. After them the drawer opened in all six practice scenes, five with knobs and one with bars, and in Kitchen 42, which the mind never saw.

## Practice

| Scene (layout, style, seed) | Handle | Unchanged champion, 150 s limit | This run | Wakes |
|---|---|---|---:|---:|
| 1, 38, 777 | knob | not opened, 2 of 2 tries | 154.7 s | 2 |
| 2, 38, 777 | knob | not opened, 2 of 2 | 27.0 s | 0 |
| 5, 38, 777 | knob | not opened, 2 of 2 | 49.3 s | 0 |
| 16, 38, 777 | knob | not opened, 2 of 2 | 44.3 s | 0 |
| 38, 38, 1777 | knob | not opened, 2 of 2 | 26.7 s | 0 |
| 3, 3, 777 | bar | not run | 14.2 s | 0 |

The champion's tries come from another experiment's survey of the same scenes. Each scene here ran once.

## Held-out visits, body frozen first (commit f321841)

| Kitchen | Champion | Mind's body | Stopped at |
|---:|---|---|---|
| 42 (knob) | 0/8, 0 falls | **6/8**, 0 falls. Drawer open at 32.0 s | OpenCabinet, until the 900 s cap |
| 36 (bar) | 8/8 in 834 s, 1 fall | **2/8**, 1 fall. Drawer open at 12.1 s | TurnOnSinkFaucet, until the 900 s cap |

One visit each, same frozen `visit.py` as the baseline.

**Did the change break the tap in Kitchen 36?** Nothing here says so. The same tap was tried again with both bodies (drawer, drawer, tap; 600 s limit; unscored, in `held-out/`):

| Body | Time the tap took, every run so far | On within 600 s of the visit |
|---|---|---|
| Unchanged champion | 551 s (scored visit), 93 s (on the harness), not on, not on | 2 of 4 |
| Mind's body | not on in 878 s (scored visit), 24 s, 220 s, not on | 2 of 4 |

The tap is a coin toss for both, so the champion's 8/8 in Kitchen 36 was partly luck. Four runs each can't rule out a small difference. One more repeat of the mind's body was cut off by a machine pause about 85 s into the tap, not yet on, and is not counted.

## What the mind found and changed

From the log alone, the mind concluded that the hook drags the drawer about 13 cm out and slips off the knob, and that the body does not notice, aims at the old shut position and pushes the drawer closed again. It then:

- added a move, `drawer_rim`, that hooks the fingers behind the front's top edge once the drawer is ajar, so the handle type no longer matters
- made the body look again after each miss, and count a drawer as ajar when it stands out from its neighbours
- shifted the pinch so that a finger, not the gap between two fingers, meets the knob

Its own account, mistakes included, is [practice/journal.md](practice/journal.md). The code change is [practice/mind.patch](practice/mind.patch), 4 files.

## Limits

- One mind, one run. Another might need more wakes, or fail.
- The mind was one agent that kept its memory across wakes. The harness's own setup starts a fresh mind on each wake.
- It was told not to look at other work on the machine. Nothing enforced that. Its patch and journal show no sign of outside help.
- All five knob scenes use one cabinet style. Kitchen 42 uses another.
- It says itself that its new pinch does not grip as designed: the thumb closes on air and the bent index finger drags the knob.

## Run it

`practice.sh LEARNER "LAYOUT:STYLE:SEED ..."` starts the scenes and waits for a mind. [BRIEF.md](BRIEF.md) is everything the mind was told, besides the harness's own wake letter. `digest.py RUN` turns a run's log into a timeline, hand tracks and pictures. `body/` is the frozen result.
