# BlockRotateXYZ

Success at the last step, reflexes and body frozen before confirmation:

| | published | 150 fresh seeds | 1,000 more, same frozen body |
|---|---:|---:|---:|
| no touch | 92% | **94.0%** | 91.9% |
| 92 touch sensors | 93% | **93.3%** | 93.2% |

**This matches the published result; it does not beat it.** The 1,000-seed column is the better estimate.
We got there with about 14 million practice steps on 4 CPU cores, roughly 3.5 hours for each reflex.

**How it works.** One small network per version, practised in the task's own simulator (`../inhand/practice.py`: off-policy, hindsight goals,
own experience only). That is the same family of method as the published numbers, so the turning skill is learned, not written.
Around it, written by hand (`../inhand/feel.py`, `body.py`): the block's 24 symmetries are folded away, fingertips are placed relative to the
block, the quaternion's sign is kept (20% of starts need more than 180 degrees), and every rung closer to the goal is a bet.

**The bets do not raise the score here.** With one reflex a missed bet has nowhere else to go, so I also gave the body two reflexes from
two practice seeds: no gain (table below). The bets do say what failed: about one "closer" bet in 20 is missed.

**What touch was worth: about 2 points, and faster learning.** Two practice runs each, same recipe, same 1,000 new seeds:

| reflex | practice seed 0 | practice seed 1 | both, behind bets |
|---|---:|---:|---:|
| no touch | 91.3% | 91.5% | 90.3% |
| touch | 92.7% | 94.0% | 93.9% |

- Touch minus no touch: +2.0 points, 95% interval 0.5 to 3.4 over episodes. Both touch runs beat both others, but with only two runs each
  the luck of practice itself is not well measured.
- In practice, touch was ahead early in both pairs: 39 and 29% against 27 and 23% at 2M steps, 67 and 62% against 53 and 53% at 4M.
- Setting the touch readings to zero in the seed 0 touch reflex drops it from 93.2% to 85.5%, so it does use them.

The runs are not perfectly matched: no-touch seed 0 and touch seed 1 were each interrupted once more, and their last saves are at 13.75M steps, not 14M.
The camera tier is not wired for the Shadow Hand worlds, so there are two confirmations here and not four.

**Failures that remain** (19 in the two confirmations): 11 reached the goal and lost it again, 8 never got there. 8 of the 19 ended off the hand.

**Tried**

| what | result on development seeds |
|---|---|
| my own first practice loop, joint angles only | about 1% wins after 6.5M steps |
| 200 planner episodes mixed into practice (`../inhand/plan.py`) | slower: 13% at 1.5M steps, 23% without them (one run each, and the first one had an interruption) |
| discount .93 in place of .98 | 11% against 6% at 1M steps (one run each) |
| freezing the grip once at the goal (`history/02`) | no gain: 90.3% against 92.0%. The frozen grip slipped about five times an episode |

**What to change first.** Losing the block after arriving is the largest loss. Practise a second reflex only for keeping it there, and give it
its own bet beside `keep`; the turning reflex stays as it is. After any patch, rerun seeds 100 to 399 (these reflexes: 90.3% without touch, 93.0% with).
Changing `feel.py` breaks every stored reflex, because the networks expect exactly those inputs.
