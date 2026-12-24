# hammer_nail: Panda arm, Allegro hand

Success %, 150 fresh seeds per cell (4000000 to 4000149), body frozen and pushed first (`FROZEN.sha256`).

| eyes | without touch | with touch |
|---|---:|---:|
| exact poses | 100 | 100 |
| camera-like poses (late, biased, jittery) | 99.3 | 100 |
| covered (as camera, and blind to the hammer once the hand is on it) | 100 | 100 |
| exact, hammer mass varied by 25% | 100 | not run |

Best published: 84.7 (pi0.5, trained on 100 human demonstrations, **working from camera images**). Ours is told where the hammer and nail
are and saw no demonstrations, so this is not a like-for-like win. Median win: 5.2 s of the 20 s allowed.

This is the second freeze. The first scored 100, 98.7 and 99.3 on the kit's confirmation seeds (`results/first-freeze/`).
All five of its failures were the same bug: **the hand was holding the hammer, in two cases right over the nail, judged it lost, and let go.**
The rule asked for two fingers to lag their targets, and one relaxed finger was enough to break it.

## What touch was worth: nothing we could measure

| camera error (60 seeds each) | without touch | with touch |
|---|---:|---:|
| x2 | 100 | 100 |
| x3 | 91.7 | 91.7 |
| x5 (15 mm, 10 deg) | 60 | 65 |

The one normal-noise failure without touch, and three episodes in 60 at x5, are too few to call a difference.
The finger angles already say what the pads say. With the hammer hidden in the fist, its tilt is predicted to 6.4 deg (median, held-out seeds)
from the 16 finger angles, 7.2 deg with pad forces added, and 13.2 deg by always guessing the average.

## Versions (`history/`)
1. First grasp: closes on the handle, drops it during the lift.
2. Wrap first, squeeze second, and three places to hold. 120 of 120 development seeds with exact poses, 92 of 100 with the camera tier.
3. Looser "is it held?" check, and a grip from the other side: 199 of 200, camera tier.
4. Hammer pose from finger angles when the hand hides it. This is the first freeze.
5. "Held" means any lag left over in the whole fist, or two pads pressed. Second freeze.

## What still fails
A dropped hammer lies on its side, 3 cm off the table, and this grip cannot pick it up from there. The one failure above dropped it off the table.
Almost every win comes on the first try, so the bets were most useful to the author, as a record of what went wrong, and hardly ever rescued an episode.

## For other hands
- Close in two phases: all fingers touching before any of them presses.
- **Before letting go, demand strong evidence of a drop.** A false alarm costs as much as a real one.
- The arm lags its target by about 0.4 s. For a fast strike, aim 25 cm past the nail.
- The task's rule counts one impact on several steps in a row, so one firm blow is enough.

`fit_feel.py` used the simulator's true hammer pose on development seeds 1000 to 1199 to fit `feel.json`. The body never sees it.
The JSONs say `dev` because the seeds were passed by hand.
