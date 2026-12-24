# PenRotate: work in progress, nothing confirmed yet

Published (last step, reinforcement learning from state): 27% without touch, 32% with 92 touch sensors.
Ours, without touch: **71% of 200 development seeds**.

| version | what changed | development score |
|---|---|---:|
| 01 | nearest of 196 practised moves, plus joint nudges | 42% of 60 |
| 02 | 959 moves, no nudges | 60% of 200 |
| 03 | wrist lean at the end | 53 to 62% of 200 depending on timing, no clear gain, dropped |
| now | 1,511 moves of 6 knots, chosen by the scorer's own error | 71% of 200 |

The moves come from offline search in the simulator (`practice/practise.py`), without demonstrations. The body replays one move
open loop, which works because the pen always starts in the same orientation and a move repeats to about 0.3 degrees.
About 8% of goals cannot score even when met exactly, because the scorer treats a quaternion and its negative as different.
