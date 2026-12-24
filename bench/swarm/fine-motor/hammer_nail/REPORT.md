# hammer_nail: Panda arm, Allegro hand

Confirmed on 3 x 50 fresh seeds per row with the body frozen first (`FROZEN.sha256`, pushed in the commit before the scores).

| eyes | without touch | with touch |
|---|---:|---:|
| exact poses | 100.0 | 100.0 |
| camera-like poses (late, biased, jittery) | 98.7 | 98.7 |
| covered (also blind to the hammer once the hand is on it) | 99.3 | 99.3 |
| exact, hammer mass varied by 25% | 98.7 | not run |

Best published: 84.7 (pi0.5, trained on 100 human demonstrations, **working from camera images**). Ours is told where the hammer and nail are
and saw no demonstrations, so the two numbers answer different questions. Median win: 260 of 1000 steps.

## What touch was worth: nothing here
Pad forces changed no outcome in 450 paired episodes. The hammer rolls up to about 30 degrees as the fist closes, and the pad forces do show which way.
So do the 16 finger angles: predicting the hidden hammer's tilt from angles alone is off by 6.4 degrees (median, held-out seeds), with touch added 7.2,
and always guessing the average tilt 13.2. Even that average guess won 98.8% of 80 development seeds, because the hammer face is 6 cm wide.
A task this forgiving cannot show what touch is for. Peg assembly can.

## Diffs that mattered (`history/`)
1. First grasp: closes on the handle, then drops it during the lift.
2. **Wrap first, squeeze second**, and three places to hold: 0 of 3 to 20 of 20 development seeds.
3. **Camera noise took it to 92%**, mostly because a too-strict "is it held?" check let go of a hammer that was held. Loosening it, plus a grip from the other side: 99.5% of 200.
4. Hammer pose from finger angles when the hand hides it.

## What still fails
Five different episodes failed across the seven runs. In the wakes, the hammer is down on its side in all five: they start with a drop and end with it, 3 cm off the table, where this grip cannot reach.
**No confirmation episode that missed a bet went on to win.** The bets detect the drop; the body has no answer to it. A side pinch or a stand-it-up move is the next thing to grow.

## For other hands
- Close in two phases, all fingers touching before any of them presses.
- A false "I dropped it" costs as much as a real drop. Let go only on two signs that agree.
- The arm lags its target by about 0.4 s. For a fast strike, aim 25 cm past the nail.
- The task's rule counts an impact on several consecutive steps, so one firm blow is enough.

`fit_feel.py` used the simulator's true hammer pose on development seeds 1000 to 1199 to fit `feel.json`. The body never sees it.
