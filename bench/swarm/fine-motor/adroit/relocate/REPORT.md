# Adroit relocate

150 fresh seeds per row (3 x 50), body frozen first. "Any" is the environment's own success (ball within 10 cm of the target), "held" means for more than 25 of 200 steps.

| eyes | touch | any | held | median first success |
|---|---|---:|---:|---:|
| exact | off | 100.0 | 100.0 | 0.67 s |
| exact | on | 100.0 | 100.0 | 0.74 s |
| camera | off | 99.3 | 98.0 | 0.77 s |
| camera | on | 98.0 | 97.3 | 0.84 s |

Best published without demonstrations: reaches 90 (DAPG paper, reinforcement learning from scratch, from state).

**How it carries.** Above the ball, down, close, straight up, then to the target with a speed limit. If the ball is no longer where the
hand is, the bet is lost at once and the hand goes back for it.

**What each sensor was worth** (40 development seeds)

- Touch: slightly negative. Waiting for thumb and two fingers to press costs 0.07 s and saves no drops.
- Remembering where the hand was: everything. The ball is compared with the last 15 hand positions instead of the current one. Without
  that, a moving hand looks as if it had dropped the ball, and the camera tier falls from 100 to 12.5 (held: 95 to 0).

**Misses.** All with the camera: grips that let go during the lift, with too little time left for a second try.

**Tuning.** The mind wrote the stages; the first version already picked the ball up. The numbers were tuned on development seeds 0 to 299.
