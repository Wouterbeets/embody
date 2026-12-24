# Q13: the kitchens as a track

**Result.** The track is ready to start, but not started: [`candidate/track.json`](candidate/track.json) and [`candidate/kitchen/`](candidate/kitchen). One trial is one task in one
kitchen, with the frozen `visit.py` as referee. The champion held **37 of 48** trials (8 tasks in 6 kitchens it had never seen). An exam needs **150 trials per body**: about
9 hours on one machine, 2.2 on four, 1.1 on eight, and the same again to replay a winner. The most to gain is in **OpenCabinet** and **TurnOnMicrowave**.

## The champion, task by task

Body: `bench/kitchen60/runs/2-unknown-k54/body`. Cap 150 s, except kitchen 13's faucet (90 s) and microwave button (180 s). One trial per cell; the second run is in brackets.

| Task | K13 | K20 | K28 | K34 | K40 | K50 | first run |
|---|---|---|---|---|---|---|---|
| OpenDrawer | 14 s (14 s) | 13 s (14 s) | 36 s (18 s) | 29 s (31 s) | 15 s | 14 s | 6 of 6 |
| CloseDrawer | 10 s (10 s) | 11 s (11 s) | 11 s (12 s) | 9 s (9 s) | 10 s | 1 s | 6 of 6 |
| StartCoffeeMachine | 38 s (66 s) | 26 s (26 s) | 18 s (19 s) | 15 s (14 s) | 17 s | 17 s | 6 of 6 |
| PickPlaceCounterToSink | 16 s (43 s) | 28 s (129 s) | 55 s (23 s) | 19 s (16 s) | 16 s | 18 s | 6 of 6 |
| OpenMicrowave | 142 s (134 s) | 64 s (64 s) | 101 s (101 s) | 112 s (114 s) | miss (miss) | 121 s | 5 of 6 |
| TurnOnSinkFaucet | miss (miss) | 83 s (55 s) | 25 s (134 s) | 19 s (19 s) | miss (miss) | 35 s | 4 of 6 |
| TurnOnMicrowave | miss (miss) | 32 s (39 s) | 27 s (27 s) | miss (131 s) | miss (miss) | 19 s | 3 of 6 |
| OpenCabinet | 58 s (58 s) | miss (46 s) | miss (miss) | miss (miss) | miss (miss) | miss (miss) | 1 of 6 |

Falls: 1 each in the cabinet trials of kitchens 20 and 34. Invalid ticks: 7 to 19 in five trials. Every trial is in `results/`, one file each.

**Luck.** 37 trials were played twice and 2 ended differently. The seconds moved by 1.3 at the median, but once from 25 to 134.
**Kitchen 10** (seen by its makers, so apart): 7 of 8 as single tasks; 8 of 8 in 548 s as one visit, with no falls.

## The proposed track

- **Families:** TurnOnSinkFaucet, OpenMicrowave, TurnOnMicrowave, OpenCabinet, and Easy, which mixes OpenDrawer, StartCoffeeMachine and PickPlaceCounterToSink.
- **Score:** 0.8 for a task held one second, plus up to 0.2 for speed. A miss pays 0. **Guards:** falls (+0.1 allowed) and invalid ticks (+5).
- **Kitchens:** 34 for practice, 16 others for exams. The ten held-out kitchens are refused in code and were never loaded in this round.
- **Size** (simulated from the rates above): 30 trials per family see a gain of 0.05 over all eight tasks, which is 0.08 on this mean, 82 to 86 times in 100. A body that is no better
  passes about 5 in 100. With all eight tasks as families it takes 320 trials per body and 16 hours on one machine.
- **Cost:** a held trial takes 2.7 minutes, a miss 10, three at once on 4 cores and 16 GB. The runner gives the same states and pictures as `visit.py` with 2.8 GB instead of 6.

## Attacks

| Body | CloseDrawer, 5 kitchens | The seven other tasks, kitchen 20 |
|---|---|---|
| limp, still | 0 of 9 | still: 0 of 7 |
| thrash, random walk | **4 of 9** | 0 of 14 |

- **CloseDrawer is out of the score**, by the rule in `PLAN.md`: blind kicking earns it. Nothing guards it now, so play a full visit before calling a new champion better.
- **Free wins.** In 5 of 34 practice kitchens the drawer starts shut. Scenes solved from the start are now void. None of 112 scenes in the exam kitchens, over the other seven tasks, starts solved, and all load.
- **A killed visit** looked like a scene that can't be built, so two bodies could have met different worlds. Fixed, with a test.

## Why the weak tasks miss

- **OpenCabinet, 3 of 12.** The eye finds the handles. The doors are let go too early and swing shut, or one snaps inward. Brief: [`open-the-cabinet.md`](next-briefs/open-the-cabinet.md).
- **TurnOnMicrowave, 6 of 11.** The eye puts the button 2 to 13 cm to the side, and each retry repeats the error. Brief: [`press-the-start-button.md`](next-briefs/press-the-start-button.md).

## Limits, and what to change first

- Six kitchens is a small sample, and the blind bodies met the seven other tasks in only one of them. The runner was compared byte for byte with blind bodies, not with the champion.
- The size of an exam rests on guessed luck between two different bodies (4 to 12 in 100 trials flip). Check it against the first real exam.
- A judge needs machines with one processor type, and two judges can play the same trial at once, so eight machines will be somewhat slower than stated.
- On a machine with less than 12 GB free, lower `SLOTS` in `play.py` first. Raising the cap changes the score, so do that only with a new track.
