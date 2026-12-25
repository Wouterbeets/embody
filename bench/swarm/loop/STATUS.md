# Where the loop stands

Stopped on request on 25 December 2026. No exam is open and nothing is running. Everything needed to go on is in this folder.

## What it achieved

37 experiments were briefed and seven exams played on trials nobody had practised on. Six new champions passed both the exam and its replay. The seventh candidate scored higher and was refused, because it fell more often.

| Track | Exam | Before | After | Replay on 150 or more fresh trials | What changed |
|---|---|---:|---:|---|---|
| robo12-v2, 12-motor walker | 120 trials | 0.256 | **0.639** | 0.288 to 0.637 | steers through corners, reads renamed telemetry |
| robo12-v3 | 120 | 0.639 | **0.952** | 0.625 to 0.951 | faster gait |
| robo12-v4, late motors and senses | 120 | 0.760 | **0.952** | 0.758 to 0.954 | the planning walker with searched numbers |
| g1-floor, 43-motor G1 | 60 | 0.883 | **0.913** | 0.885 to 0.915 | walking network tuned on a CPU |
| g1-floor | 60 | 0.895 | **0.923** | 0.909 to 0.928 | regrown from notes around that network |
| g1-floor-v2, late senses | 140 | 0.849 | **0.867** | 0.832 to 0.864 | both merged |

Scores of different versions can't be compared: each version made the job harder. In versions 1 to 3 of the 12-motor world the ice was not really slippery, because only the floor's friction was lowered; it is from version 4 on.

## What it taught

- **Notes help the next body.** Fresh minds with notes built walkers averaging 0.81, without them 0.55 (8 bodies each, p = 0.0002, [Q21](rounds/Q21-do-notes-compound-again)). On a different robot the same kind of notes gave 0.80 against 0.50 ([Q33](rounds/Q33-notes-on-another-robot)). The ideas travelled, the numbers didn't. A small mind with the notes got nowhere (0.006).
- **One sentence from a person can be worth a lot,** when it holds a fact the robot can't find out and the body can act on it: 83 against 19 successes in 100 ([Q23](rounds/Q23-a-body-that-can-obey)). When the model could work it out alone, our sentences were not shown to beat its own advice ([Q28](rounds/Q28-empty-the-dishwasher)).
- **Noticing that a move keeps failing** opened 27 of 32 stuck drawers and taps, where the kitchen champion opened 2 ([Q20](rounds/Q20-change-your-mind)).
- **Kitchen repairs join well, but don't carry over by themselves.** The joined body held as many tasks as the champion in fresh kitchens, 38 of 48 each, only faster ([Q29](rounds/Q29-one-kitchen-body)). So the kitchen champion has not been beaten.
- **Cutting a body into small parts did not make it easier to repair** in the one test we ran ([Q25](rounds/Q25-how-patchable)).
- **The judge needed attacking.** Three rounds found ways to win without being better. All that were found are repaired ([Q07](rounds/Q07-attack-the-loop), [Q11](rounds/Q11-attack-again), [Q32](rounds/Q32-third-attack)).

Every claim with its evidence and the case where it breaks is a card in [state/lessons/](state/lessons). Exams and champions are in [state/BOARD.md](state/BOARD.md).

## Stopped before the end

| Round | State when stopped | First step next time |
|---|---|---|
| [Q30](rounds/Q30-walk-on-with-late-senses) G1 walk with late senses | done in practice: 0.898 against the champion's 0.873 on 140 fresh trials, better in all seven families. **No exam taken** | `loop.py freeze g1-floor-v2 rounds/Q30-walk-on-with-late-senses/candidate`, then `judge` |
| [Q31](rounds/Q31-walk-on-a-hill) walk on hills | better in practice: 0.730 against the champion's 0.457 on the same 160 fresh trials, 151 of them better, falls 0.45 against 1.30 per trial. **No exam taken** | `loop.py freeze robo12-v5 rounds/Q31-walk-on-a-hill/candidate`, then `judge` (about 30 minutes, plus an hour for the replay); then search its numbers on hills |
| [Q18](rounds/Q18-open-the-cabinet) wall cabinets | 8 of 12 fresh kitchens, champion 4 of 12; two fixes came from failures in those kitchens, so the clean figure is 5 | play unseen scenes and the other seven tasks before merging |
| [Q34](rounds/Q34-many-kitchens) many kitchens | a better cabinet motion, tuning kitchens only; not compared with the champion | play `wip/body` on the visits its report lists, then the closed third |
| [Q35](rounds/Q35-check-every-patch) check every patch | `loop.py regress` works and is merged; whether it makes repairs safer is open | score the pair of chains, play two more |
| [Q36](rounds/Q36-the-whole-load) whole dishwasher | 17 of 48 things on the counter with places 2 cm off; plates and bowls mostly, no glasses | the glass grip, then notice an empty hand |
| [Q33](rounds/Q33-notes-on-another-robot) notes on another robot | main question answered; the third robot was not run | its report has everything ready |
| [Q09](rounds/Q09-mind-for-new-senses) a mind for unreadable senses | target missed: 33 of 40 minds could read their own new telemetry form after one wake, but unseen forms carried over only partly (units 22 of 30, quaternions 20, a missing sense 15, unknown from the start 0). One longer rule without a mind matched or beat them on units and quaternions | score the six old families for the other 25 first repairs and all later ones |
| [Q37](rounds/Q37-is-the-kitchen-exam-sound) is the kitchen exam sound? | no free wins in what was played, but only a small part was (a fumbling body: 0 of 14). A leak through a body's log was found; its [patch](rounds/Q37-is-the-kitchen-exam-sound/patches/kitchen-log-and-scene.patch) is **not installed**, because half of it never ran in the real simulator | one real trial with the patch, install it, finish the plan, all **before the first kitchen exam** |

## To pick it up again

1. Read [README.md](README.md), then [WORKER.md](WORKER.md). `LOOP_HOME=$PWD/state python3 loop.py board` rebuilds the board from the records in this folder. Exams need root on Linux and `mujoco` 4.2.0.
2. Start with the exams of Q30 (about 50 minutes on four cores, plus the replay) and Q31. Both beat their champion clearly in practice.
3. Kitchens 6, 12, 18 ... 60 are held out and must never be tuned on. The sixteen exam kitchens are closed for practice; [SEEN.md](state/kitchen/SEEN.md) says who has seen what.
4. Whoever builds walkers for `robo12-v5` must not open `kit/robo12rough/unlisted.py`, its test, or `patches/3-*` in Q32.
