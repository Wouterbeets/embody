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

**The bets do not raise the score here.** There is only one reflex per version, so a missed bet has nowhere else to go.
They say what failed: about one "closer" bet in 20 is missed, and the block leaves the goal after arriving about 0.4 times an episode.

**What touch was worth** (one practice run each, same recipe, second runs under way)
- Final score: +1.3 points on 1,000 paired seeds, 95% interval -0.9 to +3.5. No clear gain.
- Learning speed: touch was ahead in practice almost all the way: 39% against 27% at 2M steps, 67 against 53 at 4M, 78 against 71 at 6M.
- Setting the touch readings to zero in the touch reflex drops it from 93.2% to 85.5%. It uses them, but a hand that never had them does as well.

The two runs are not perfectly matched: the no-touch one was interrupted once more and its last save is at 13.75M steps, not 14M.
The camera tier is not wired for the Shadow Hand worlds, so there are two confirmations here and not four.

**Failures that remain** (19 in the two confirmations): 12 reached the goal and lost it again, 7 never got there. 9 of the 19 ended off the hand.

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
