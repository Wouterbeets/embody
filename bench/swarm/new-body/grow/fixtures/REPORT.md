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
