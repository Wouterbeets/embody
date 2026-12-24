# fixtures (drawer, coffee button, faucet): the front half of the list

Times are UTC. Sealed: kit, notes and `grow/` only.

- **24 Dec 14:49** start. Reading the notes; installing the RoboCasa kitchens.
- Plan: freeze each kitchen into a plain MuJoCo model with its own success test, so that a trial needs no RoboCasa loading. Tune in kitchens 1-5 and 7-11, confirm in others that are not held out. The eye is a stand-in (true place plus 2 cm of error) until `grow/eye/` lands.

## 15:12 UTC, open drawer: 9 of 10 (STAND-IN EYE, frozen kitchens)

Measured in my own plain-MuJoCo copy of the kitchens (`work/frozen.py`), not yet in the judged visit. The eye is a stand-in: true place + 2 cm error.
- Kitchens 1-5, 7-11, fresh seed 4, one visit each, 35 s: **9 of 10 held**, all on the first grip, median 12.2 s, 4 falls while rising, tick 0.3-0.46 ms.
- The five hardest (1, 4, 5, 10, 11), seeds 2 and 3: 10 of 10 held, 8 on the first grip. These seeds were used right after the fix below, so read them as tuning.
- Miss: kitchen 3, two falls and one empty grip in 35 s.
- What did it: jaws closing up and down on the bar, hand pitched 0.8 rad, pushed in until it touches; turning the hand inward 0.5 rad during the pull; the idle hand held behind the hip (in front, its thumb shut the drawer again); squeeze 0.62 Nm; 3.5 cm of extra pull.
- Next: real judged visits, the real eye, then close drawer, coffee button, faucet.

## 16:30 UTC, open drawer: 10 of 10 in the JUDGED RUNNER with the REAL EYE

`visit_senses.py --senses lidar`, one visit each from the floor, seed 777, my own body plus `grow/eye/` (first weights) and the getup of `body-v4/`.
- Kitchens 1-5 and 7-11: **10 of 10 held**, every one on the first grip, **no falls**, 11.2 to 16.6 s, median 13.2 s, tick 0.45 to 0.50 ms average. I tuned in these kitchens.
- The getup made the difference to the falls: 4 falls in ten visits before, none now.
- The eye put the handle 0.5 to 3 cm off in the visits I compared (1, 2, 5). It needs a metre of distance, so the body first steps 22 cm back and looks.

## Close drawer, coffee button, faucet, all with the STAND-IN EYE in frozen kitchens
| Skill | Kitchens 1-5, 7-11, one visit each | Notes |
|---|---|---|
| Close drawer | 10 of 10, and 10 of 10 on a second seed | median 10 s |
| Coffee button | 10 of 10, and 10 of 10 on a fresh seed | median 13.9 s; earlier versions 6 to 9 |
| Faucet | 4 of 10 (goal 7) | handed over at 16:10 |

Coffee and faucet now belong to the thread that works in `fixtures-3/`; everything it needs is in `HANDOVER-coffee-faucet.md`.
`arms.py` is grow/hands' file with three additions: `press` (force at the hand as feed-forward), `give` (softer trunk while pressing), `rest` (null-space posture).
