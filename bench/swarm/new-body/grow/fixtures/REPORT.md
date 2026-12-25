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

## 25 Dec, 02:20 UTC: both drawer skills finished, in the form of SKILL-FORM.md

Everything here is the JUDGED RUNNER with the REAL EYE, one visit each from the floor, seed 777, unless it says "copy" (frozen kitchens, STAND-IN EYE).

| Version | Task | Kitchens | Held | Notes |
|---|---|---|---|---|
| close1 (24 Dec, own module) | close | 1-5, 7-11 | 10 of 10 | tuned there; one fall; 8.9 to 13.5 s |
| open3 | open | 13-17, 19-23 | 8 of 10 | no falls; missed 20 (round a corner), 22 (cannot be opened) |
| close4 | close | 13-17, 19-23 | 9 of 10 | after a fix made on 13; missed 22; 21 was over after 1 s |
| open4 | open | 20, 8 | 2 of 2 | 20 with the turn to the corner; a fall in 8 |
| v8a, v8b | open | 38, 43, 52, 14, 16, 20 | 5 of 6 | runner with lidar from here on; 38, 43 and 52 were known failures; 43 missed at first (40 s, hand on top of the front) and held after a fix; both runs were stopped early to change the code; 20 opened and slid back |
| v8d | open | 1, 16, 20, 25, 26, 28, 31, 32, 43, 52 | 9 of 10 | no falls, 12.3 to 24.8 s; missed 25 |
| v8c, v8f | close | 13, 20, 25, 26, 28, 31, 32, 38, 43 | 9 of 9 | no falls; 38 and 43 were over within 3 s, they start almost shut |
| v8e | open | 37 (and 25) | 1 of 1 | 25 was stopped at 20 s after it chose the neighbour's drawer |
| v9a | open | 1, 20, 25, 34, 40 | 5 of 5 | no falls, 12.3 to 16.6 s; newest merged body with `works.diff` |
| v9b, the delivered file | open | 16, 43 | 2 of 2 | no falls, 20.5 and 20.3 s |
| v9c | close | 13, 20 | 2 of 2 | a fall in 20 |

- First visits ever, nothing tuned there before: 25 (missed, fixed later), 26, 28, 31, 32, 34, 37, 40 for opening: 7 of 8. The other thread ran 37 and 40 with earlier versions.
- After v9a one number changed (`deep`, see below). With it: copy, kitchen 16 4 of 4, 14 2 of 2, 43 2 of 4 within 40 s (the misses were still trying), and the short test 6 of 6 in 60 s.
- Before that change, copy: 18 of 18 free kitchens, one visit each, median 14.3 s, two falls.
- The old body's rates in the notes for comparison: open 71 %, close 25 %.

What was learned:
1. **Shallow bars slip whatever the grip.** Slip grows with force times time, so a pinch loses such a bar after 6 to 15 cm. The hand then goes over the front, palm down with bent fingers, and drags the drawer from inside. That needs no friction, but the drawer must stand about 9 cm open.
2. **A retry must not undo the last one.** A half-open drawer weighs nothing and was pushed shut at every new grip. The way back in is now soft, and each grip closes at another place (`OFFSETS`).
3. **Knobs** of 3 cm fall between the two fingers unless the hand is 2 cm to its side.
4. **Corners.** The heading comes from the eye's `front`, the hand is the one away from the corner. A neighbour's drawer is ruled out by distance: the robot is laid 0.65 to 0.8 m from its own.
5. **A simulator fault that looks like a fall.** See `skill/README.md`, last lines; `work/jolt.py` replays it.

Tuned in kitchens that were closed for practice on 24 Dec at 21:03: 15, 17, 21 and 23 (grip and drag), 45 and 47 (corner, other hand, soft way in, order of the grips). Results there are not fresh.

Weak spots: kitchen 43 needs two or three grips (20 to 48 s in the copy). The first pull on flat strips brings 7 to 18 cm, and below 9 cm the drag misses.
Next, if anyone goes on: a first grip that brings such bars past 9 cm every time.
