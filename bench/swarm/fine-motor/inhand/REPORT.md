# Shadow Hand: turn and place an egg and a block

`HandManipulateEgg-v1`, `HandManipulateBlock-v1` and their `_ContinuousTouchSensors` versions. Position and rotation both have to be
inside 1 cm and 0.1 rad at the last step of the episode. Body and reflexes were frozen before confirmation, and each was confirmed once.

| | published | 150 fresh seeds | 1,000 more, same frozen body |
|---|---:|---:|---:|
| egg | 82% | **94.0%** | 93.3% |
| egg, 92 touch sensors | 83% | **94.7%** | 97.1% |
| block | 30% | **49.3%** | 45.3% |
| block, 92 touch sensors | 43% | **64.7%** | 66.1% |

The 1,000-seed column is the better estimate. All eight numbers are above the published ones, which are read off learning curves at convergence.

**How it works.** The skill is learned, not written. One small network per version practised for 19.75M steps in the benchmark's own simulator
(`practice.py`: off-policy actor-critic with hindsight goals, own experience only, 4 CPU cores, about 5 hours). That is the same family of
method as the published numbers, and it sees the same state. No demonstrations, no planner, and no simulator in the body.
Written by hand around it (`feel.py`, `body.py`): the block's 24 look-alike poses and the egg's spin are folded away, fingertips are placed
relative to the object, and the quaternion's sign is kept, because the benchmark counts q and -q as a full turn apart (17% of goals need
more than 180 degrees). We did not retrain without each of these, so what each one is worth is unknown.

**The bets do not raise the score.** With one reflex per version, a missed "closer" bet has nowhere better to go. They do say what fails.

**What touch was worth** (one practice run per side, same recipe and random seed; second seeds are under way)
- Block: +20.8 points on 1,000 paired seeds, 95% interval 17.0 to 24.6. Egg: +3.8, interval 2.0 to 5.6.
  On the 150 confirmation seeds: +15.3 (5.1 to 25.6) and +0.7 (-4.0 to 5.4).
- These intervals cover the test episodes only, not the luck of a practice run.
- Learning speed: at 4M steps the egg was at 50% with touch and 11% without.
- The touch reflexes lean on touch: with every reading set to zero they fall to 38.6% (block) and 82.6% (egg), below the no-touch ones.
- The camera tier is not wired for these worlds, so there are two confirmations per object and not four.
- Every run was interrupted twice and restarted with an empty memory, at different points.

**Failures that remain** in the confirmations: 146 of 600. In 101 of them the object was on the goal at some point and left it again.
Every one of the 17 egg failures is of that kind. Only a handful were dropped.

**Tried**

| what | development result |
|---|---|
| 8 samples per step in big batches | 0 to 1% after 1 to 2M steps, unstable |
| 4 small updates per step of all hands | the change that made it learn |
| progress reward as a discounted potential | no controlled test; an early claim that it stopped the hand from coming and going was withdrawn |
| cutting the learning rate to 0.3 at 14M steps | block without touch 26% to 42% within 1M steps, block with touch 44% to 56% within 0.25M |
| stricter tolerance in practice (`--tight .7`) on the block | no gain: 40 to 49% between 17 and 19.5M steps, against 42 to 51% without |
| holding the fingers still on arrival | no gain on 100 seeds: 85 to 92% in three settings, against 91% |
| leaning the aim against the remaining error | 89% and 88%, against 91.5% without |
| a second egg reflex to take over on a miss | 92.0% against 91.5%, 200 seeds |

**What to change first.** Staying on the goal is the loss worth attacking: practise a second reflex that starts on the goal and only has to keep the
object there, and give it the `tend` bet. A new reflex is a file, `reflex-KIND[-touch]-N.npz`, and the body picks it up. Changing `feel.py`
breaks every network here, because it defines what they see. After a patch, re-run the 1,000 seeds (`--seeds 4000000:4001000`).

**For another hand.** Try more, smaller updates before a cleverer method. Set `OPENBLAS_NUM_THREADS=1`, since its idle threads halved our speed. Fold away
symmetries the hand cannot feel.

`practice-logs/` has the learning curves, `ablations/numb.py` the zeroed touch, and the clips show development tries, with the goal floating above the hand.
