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

**How it learned.** `practice.py` returns the simulator to places it has already reached and tries one short finger move from there, about
1.04 million short tries in under an hour on 4 cores. It aims at a 21 x 21 grid of directions, never at a benchmark seed. Resetting to saved states is
something a training run does; the finished body never touches the simulator.

**What did not work** (`history/`): random variations of whole moves stalled at 36 % of directions held, and drilling one
direction at a time at 37 %. Short tries from saved places held 82 % and reached all of them. Keeping the quickest way to each place, not only the
calmest, mattered: before that the two seconds ran out on the way.

**Touch:** not used. **Misses:** none by the environment's rule. About 2 % pass through the goal without staying long enough.

**Next.** Practise with disturbances on, and correct the fingers from the pen's position while the move plays.
