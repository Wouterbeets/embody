# Adroit pen

150 fresh seeds per row (3 x 50), body frozen first. "Any" is the environment's own success, "held" means in the goal for more than 20 of 200 steps.

| eyes | touch | any | held | median first success |
|---|---|---:|---:|---:|
| exact | off | 100.0 | 98.0 | 1.35 s |
| exact | on | 100.0 | 98.0 | 1.35 s |
| camera | off | 100.0 | 98.7 | 1.35 s |
| camera | on | 100.0 | 98.7 | 1.35 s |

Best published without demonstrations: reaches 90 (DAPG paper, reinforcement learning from scratch, from state).

**Read this first: it is a memory, not a skill.** In this benchmark the pen starts in the same place every time and only the wanted
direction changes. The body picks one of 441 practised moves and plays it back. It looks at the goal once and hardly uses the pen's position.
That is why blurred eyes cost nothing. Disturb the world a little and it breaks (`shaky.py`, 100 development seeds each):

| disturbance | any | held |
|---|---:|---:|
| none | 100 | 98 |
| motor commands, noise of 0.01 of the half range | 83 | 63 |
| motor commands, 0.05 | 59 | 34 |
| pen starts 0.5 mm and 0.5 deg off | 75 | 58 |
| pen starts 2 mm and 2 deg off | 50 | 36 |

Holding completely still already wins some goals, those near the starting direction.

**It also drops the pen.** The task counts any moment in the goal, and the bar for "held" is 21 steps (0.2 s). How the same 300 confirm episodes end
(`ending.py`):

| eyes | over 20 steps in a row | in the goal at the last step | dropped after success |
|---|---:|---:|---:|
| exact | 97.3 | 75.3 | 11.3 |
| camera | 98.0 | 73.3 | 9.3 |

`clip.mp4` shows one of the drops. Practice added up time in the goal and never asked where the pen ends, so
a move that passes through the goal slowly and then lets go looks as good as a real hold.

**How it learned.** `practice.py` returns the simulator to places it has already reached and tries one short finger move from there, about
1.04 million short tries in under an hour on 4 cores. It aims at a 21 x 21 grid of directions, never at a benchmark seed. Resetting to saved states is
something a training run does; the finished body never touches the simulator.

**What did not work** (`history/`): random variations of whole moves stalled at 36 % of directions held, and drilling one
direction at a time at 37 %. Short tries from saved places held 82 % and reached all of them. Keeping the quickest way to each place, not only the
calmest, mattered: before that the two seconds ran out on the way.

**Touch:** not used. **Misses:** none by the environment's rule, but see the drops above. About 2 % pass through the goal without staying long enough.

**Next.** Score practice on where the pen is at the end, practise with disturbances on, and correct the fingers from the pen's position while the move plays.
