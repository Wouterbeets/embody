# Q15 report: the tuned legs in kitchens

**The floor gain does not show in the kitchen.** With Q06's walking network the kitchen body held 16 of 24 single tasks, and with its own network 14 of 24.
Neither fell. The first stance came 0.3 s sooner (standard error 1.3 s). By the rule written beforehand the swap is **harmless, and not an improvement**, so
there is no new body to hand in: the kitchen champion keeps its network.

| 24 pairs, same kitchen, scene and task | Champion | Tuned | Tuned minus champion, per trial |
|---|---:|---:|---:|
| Tasks held | 14 | 16 | +0.08 (se 0.12) |
| Seconds to the first stance, 23 pairs | 14.5 | 14.2 | -0.3 (se 1.3) * |
| Walks that were blocked or missed | 10 of 102 | 18 of 98 | +0.3 (se 0.35) |
| Seconds of arm or hand contact while walking, all trials | 47 | 54 | +0.3 (se 1.1) |
| Falls | 0 | 0 | 0 |
| Invalid ticks, all trials | 21 | 40 | +0.8 (se 1.1) |

\* The pair left out is kitchen 50, OpenCabinet: the champion reached a stance after 21.9 s and the tuned body never did.

| Held, by task | Champion | Tuned |
|---|---:|---:|
| OpenCabinet | 2 of 6 | 0 of 6 |
| StartCoffeeMachine | 6 of 6 | 6 of 6 |
| TurnOnSinkFaucet | 3 of 6 | 4 of 6 |
| PickPlaceCounterToSink | 3 of 6 | 6 of 6 |

Kitchens 13, 20, 28, 34, 41 and 50; frozen `visit.py`, `--floor fixed`, cap 90 simulated seconds, both bodies on one machine.

**Same use of the network.** Policy code, robot code and C kernel are byte-identical, only the two weight files differ, and both copies give the same output on 200
random states. Rate (500 Hz control, 50 Hz network) and gain caps match too. So the comparison is fair.

## How much is luck

- **The same body on the same trial differs.** Of 11 champion trials played twice, 4 changed between held and not held. The likely cause is that vision runs
  beside the control loop, so a picture lands a few ticks earlier or later; this was not tested.
- **The pick-and-place lead was luck.** 6 against 3 looked good, so both bodies played it again. The champion held 8 of 8 repeats, the tuned body 5 of 7. The
  lead of 4 that the plan asked for could no longer be reached, so the last trials were not played.
- **The cabinet deficit is not shown to be real.** The champion's win in kitchen 13 did not repeat, and OpenCabinet was not repeated for the tuned body.
- **What this could have seen:** a change of about 2.7 s in the time to the stance, or about 6 tasks in 24. A smaller effect may exist.

## The walking itself

Single walks compare better than whole trials, because each is measured against its own length (`tools/gait.py`, 125 champion and 98 tuned walks). A champion walk takes 1.3 s
plus 4.0 s per metre. Tuned walks took 0.24 s longer than that line (se 0.13), so there is no sign of faster walking.

Likely reasons, read from the body's code and not tested one by one:
- Walks are short, 0.7 m on average, and the body caps them at 0.4 m/s within 1.2 m of the goal. Q06's gain was measured on 3 s velocity commands.
- The body waits about 0.85 s after each stop before it trusts the landing. No gait shortens that.
- Within 0.6 m of a stance the body replaces the arm and waist targets by a tucked pose. The largest tuned change, arms 0.19 rad out, is then switched off.

## Arms and furniture

The wider arms did not touch more: 14 of the champion's 24 trials and 15 of the tuned body's had none at all, and the difference is far inside its error. Most contact time comes from a few trials
where a hand is stuck at a counter or oven while the body keeps pushing. The invalid ticks that were traced (kitchens 20 and 34) came while fingers pulled a handle, not while walking.

One 14 s contact probably began with the eyes. In kitchen 50 the tuned body placed the cabinet 19 cm from where the champion saw it, and was stopped 12 cm short of its stance by a
cabinet door. It backed off and tried the same stance seven times, and its estimate of the cabinet never changed. That one trial holds 7 of the tuned body's 18 missed walks.

## Differences from the plan

- The two halves (`no-arms`, `old-gains`; `tools/halves.py` builds them) were not played, because the plan asked for them only if the tuned body was worse.
- Pick-and-place repeats were added after 52 trials and stopped after 14 of 23, as described above. 68 trials were finished in total.

## Next

1. **Fix the retry loop:** after two blocked walks to the same stance, drop the target and search for it afresh. Being stuck costs whole tasks; the gait does not.
2. **Tune for the kitchen's walks, if at all:** short walks, stops, the tucked arms, and seconds to a settled stance as the score.
3. **Repeat every kitchen trial.** With 4 of 11 flipping, one visit per kitchen says little about a small change.

**Files.** `results/tables.txt` has every trial, `results/measures.json` the same as data, `results/gait.txt` the walks. `tools/trials.py` plays, `tools/read_trials.py` measures.
