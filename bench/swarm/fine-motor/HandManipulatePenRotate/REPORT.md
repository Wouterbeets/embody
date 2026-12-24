# PenRotate

**88% on 150 fresh seeds** (88, 90 and 86% in the three blocks of 50), against 27% published without touch
and 32% with 92 touch sensors. Success is read at the last step, as in the paper. Body frozen before confirmation, seeds used once.

These seeds were kind: only 5 of the 150 goals cannot be scored, where about 8% is normal, and 400 development seeds gave 80%.

**How it works.** The pen always starts in the same orientation and only its position varies, by about 5 mm. So one open-loop move ends the
same way nearly every time. `practice/practise.py` searches for moves in the simulator, one unreached goal at a time (about 120,000 tries).
`practice/rehearse.py` then plays each of the 1,573 moves from 20 starts. The body picks the move whose rehearsals from starts like this one
ended nearest the goal, and bets on it. No demonstrations, and no simulator in the body.

**What to keep in mind.** The published numbers come from closed-loop policies trained by reinforcement learning. This is a memory of moves for
one fixed starting orientation. Knock the pen halfway and nothing reacts, and a pen that started some other way would need new practice.
The one bet is settled at the end of the episode, so a miss leaves no time for a second try.

| history | what changed | development score |
|---|---|---:|
| 01 | nearest of 196 moves, plus joint nudges | 42% of 60 |
| 02 | 959 moves, no nudges | 60% of 200 |
| 03 | wrist lean at the end: 48.5 to 62.5% depending on timing, no clear gain, dropped | |
| 04 | goal-by-goal practice, 7 knots, choice by the scorer's own error | 75.5% of 400 |
| body.py | choice by rehearsals from similar starts | 80% of 400 |

**Touch: worth nothing to this body.** It never reads the touch sensors, and the touch version of the benchmark has the same physics, so all 150
episodes come out the same (`confirm-exact-touch-env.json`). I did not grow a separate body that uses touch. The most touch could add here is
the 9 misses listed below where a good move was known. The camera tier is not wired for the Shadow Hand worlds.

**The 18 misses:** 9 had a move that ends within 5.7 degrees but it did not repeat, 4 had no move that close, and 5 cannot be scored: the
scorer treats a quaternion and its negative as different, so even the goal itself fails.

**To patch it.** To reach more directions, run `practise.py` on more goals, then `pack.py` and `rehearse.py`; body.py does not change. To make it
react, add a bet around tick 42 that the pen is still on the chosen move's usual path, with a second set of moves that start from there.
Named tolerances are at the top of body.py: `TIGHT` (what counts as right) and `NEAR` (how alike two starts must be).

**Lessons for another hand**
- Check how much the start really varies before building feedback. Here a memory of moves beat everything reactive I tried.
- Measure distance to the goal with the scorer's own formula. When the pen lies along x it is much stricter than the angle between axes.
- Practise towards goals that are still unreached, starting from the moves that come nearest.
