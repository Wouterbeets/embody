# franka_kitchen on hh

**Published number: none.** `BENCHMARKS.md`, `README.md`, `TODO.md` and the bench README give no score for `bench/franka_kitchen` (added in ff357bc without results; no live.json). The v0 numbers below are the first.

Conditions: hh v0 (33fc508); no modified version had landed in `versions/` by 12:21 UTC, so nothing else was tested. Original `KitchenWorld` imported unchanged; **camera off** (original: 480x360 retina). Lockstep at 12.5 Hz sim time unless marked RT; the 0.5 s stale-command rule runs on sim time in lockstep.
Mind: none needed for the main cells (`true`, a mind that changes nothing; the gate rejects it). The body was written offline by the agent running this bench, **who had read world.py and the gymnasium-robotics XML** (Panda link lengths, handle positions, hinge axes are constants in the body). So these are scores for a hand-grown body, not for discovery by a jailed mind.
Body tuned on seeds 101-112, then frozen (`results/body_frozen.sha256`) before seeds 1-6 were run. r2 and r3 were changed after seeing noisy seed 1; seeds 7-18 are held out for r3.
Seeds only change observation noise and motor noise: the start pose and the kitchen are fixed, so the clean cells are close to one repeated run.

## Adapter differences
- Flat keys added, all computed from the original state: `done_<task>`, `moved_<task>`, `stalled`, `plan`, `plan_age`. Needed because `expect` compares top-level keys only.
- `SUBJECTS=2`: two lines per tick. Subject `plan` picks a strategy (its act is only stored and echoed), subject `arm` sends `u`. No extra physics.

## Results (tasks done at once, of 7; "wakes" = per seed)
| hh | body / mode | noise | steps | seeds | tasks per seed | wakes | missed | last task at tick |
|---|---|---|---|---|---|---|---|---|
| v0 | one bet per task, one subject (`bet`) | off | 280 | 1-6 | 0 0 0 0 0 0 | 3 each | 3 each | - |
| v0 | same | on | 280 | 1-6 | 0 0 0 0 0 0 | 3 each | 3 each | - |
| v0 | same | off / on | 1500 | 1-6 | all 0 | 19-20 | 19-20 | - |
| v0 | per-tick bets (`tick`) | off | 280 | 1-6 | 7 7 7 7 7 7 | 0 | 0 | 262 |
| v0 | same | on | 280 | 1-6 | 5 7 7 7 7 7 | 1 0 0 0 0 0 | 1 0 0 0 0 0 | 280 |
| v0 | **two subjects, frozen body** | off | 280 | 1-6 | **7 7 7 7 7 7** | 0 | 0 | 262 |
| v0 | **same** | on | 280 | 1-6 | **3 7 7 7 7 7** | 11 0 0 0 0 0 | 11 0 0 0 0 0 | 280 |
| v0 | same | off | 1500 | 1-6 | 7 7 7 7 7 7 | 0 | 0 | 262 |
| v0 | same | on | 1500 | 1-6 | 6 7 7 7 7 7 | 26 0 0 0 0 0 | 26 0 0 0 0 0 | 1003 |
| v0 | r2 (`until` guard) | on | 280 / 1500 | 1 | 6 / 7 | 1 / 2 | 1 / 2 | 263 / 351 |
| v0 | r3 (r2 + follow-through limit) | off | 280 | 1-6 | 7 7 7 7 7 7 | 0 | 0 | 261 |
| v0 | r3 | on | 280 | 1-6 (seed 1 used for the fix) | 6 7 7 7 7 7 | 0 | 0 | 280 |
| v0 | r3 | on | 280 | **7-18 held out** | 7 7 7 7 5 7 7 7 7 7 7 6 (mean 6.75) | 1 on seed 11 | 1 on seed 11 | 275 |
| v0 RT | r2, wall clock | on | 280 | 2 3 | 7 6 | 0 | 0 | 267 |
| v0 RT | r2, rigged miss at tick 25, mind = `sleep 5` | on | 280 | 2 3 | **0 0** | 5 5 | 5 5 | - |

Latency: lockstep round trip p50 1-4 ms, p99 up to 63 ms (shared CPU). RT without a wake: p50 2.3, p99 26 ms, fresh acts 99.3 %. RT with the 5 s mind: fresh acts 9.1 %, 230 of 280 ticks on a stale (zero) command, 366-368 state lines dropped.
Not run: other harness versions, the 1500-step RT cell, a 20 s RT mind, `blind_vision`, a mind that starts from an empty body.

## Kept/missed per hypothesis (frozen body, two subjects, noise on, 280 steps, seeds 1-6)
Seeds 2-6: every task bet 1 kept / 0 missed. Seed 1: microwave 1/0, slide 1/1, kettle 0/3, bottom burner 0/2, top burner 0/2, light 0/2, hinge 1/1. `arm` bets (`t` = t+1) are always kept in lockstep and carry no information.

## Which primitives held up
- **expect + within on a phase: works**, but only through the second subject. Fits this bench well: 7 bets, 7 kept, 0 wakes on most seeds.
- **Laplace choice between rivals: works.** With `want` favouring the worse rival (1.0 v 0.9), kettle/handle, bottom_burner/twist and top_burner/twist each lost once on seed 1 and were never picked again on seeds 2-8 (`v0_rivals_wrongprior.json`: 3 wakes, then 0 for 7 seeds).
- **Log replay: works.** Those scores carried over eight separate hh processes.
- **void: works.** `void {"t": 0}` withdraws the bet left open by the previous process.
- **Gate and swap: work mid-episode** (live test below).

## Failures, one per primitive
1. **Blocking (act = null while a bet is open)**: `bet` mode gets one command, then nulls; the arm is stale on 252 of 280 ticks and does 0/7 on all 24 runs. Even short blocking hurts: per-tick bets stretched to within=2 / 3 / 6 give 2,3,2 / 1,0,0 / 0,0,0 tasks (seeds 2-4). The servo was not retuned for the slower rate. Fix: call `propose` every tick and send the chosen hypothesis' fresh act while its bet stays open.
2. **until** is level-triggered: a condition already true when the bet is staked ends it on its first observation. Noisy seed 1: one kettle miss with `stalled` still true became 11 misses and 11 wakes, 3/7. Not staking `until` while it already holds (r2) gives 1 wake and 6/7. Fix in hh: arm `until` only after it has been seen false.
3. **Laplace score has no cost**: microwave/hook works but is about 12 ticks slower than microwave/grasp. It was kept first, so grasp was never tried again and all of seeds 2-8 ended 6/7 at 280 steps. Fix: score ticks used, or explore ties. Tightening `within` might also do it (not tested).
4. **want x score cannot express order**: offering all open tasks with want 1.0, 0.9, 0.8... , one kettle miss on seed 1 put kettle last for good, and seeds 2-6 all ended 6/7 with kettle never tried (`v0_wantorder.json`). Fix used: the body offers only the next task. But `propose` sees neither scores nor the last result, so the body has to keep its own copy of that bookkeeping.
5. **Miss blamed on the wrong hypothesis**: on seed 1 the kettle bet was scored missed, but the arm was still finishing the microwave pull (grip slipped, 40-tick stage limit). `expect` closes at first success and has no notion of follow-through.
6. **Wake packet too short**: it carries 25 events, about 12 ticks with two subjects. That cause lay about 85 ticks back and was only visible in `events.jsonl`. The packet was 147 KB. Fix: include the whole span of the failed bet, thinned.
7. **Miss wake mid-reach**: in lockstep the world waits, so no harm. In wall clock hh blocks: one 5 s wake zeroes the arm; the dropped lines then break the arm's exact `t`+1 expectation, so 3 of the 5 wakes were caused by earlier wakes. Fix: wake asynchronously and keep the old body running; allow >= in `expect`.
8. **Swap loses in-memory state**: promotion restarts the reflex, so stage, servo integral and task queue reset mid-reach. A mind that only appends a comment after a rigged miss gave 3/7 with 7 wakes (seed 2) and 6/7 with 1 wake (seed 3); the no-op mind gave 6/7 with 2 wakes on both. Two seeds, so indicative only. Fix: hand a small state dict from the old reflex to the new one.
9. **expect is exact equality on top-level keys**: "hand within 2 cm of the handle" cannot be staked unless the world computes it, so reach phases have no bet of their own here; only task completion does.
10. Without `void`, the open bet replayed into the next episode: first task about 15-30 ticks later and one false miss on each of 2 restarts (`v0_novoid.json`).

## Live mind (the bench agent through relay_mind.py; had already read the source)
Noisy seed 1, 280 steps, body r2: woken at tick 66 on the kettle miss, found failure 5 in `events.jsonl`, edited `driver.py`, gate passed, kettle done at tick 93, 6/7 at 280 with 1 wake. A comment-only edit on the same seed and body also reached 6/7 with kettle at tick 93 (`v0_seed1_promote.json`), so **this recovery came from the reflex restart, not from the edit**. The edit shows only in later runs: r3 on seed 1 has 0 wakes, still 6/7.

## Reproduce
`/home/user/venv/bin/python run.py --hh /home/user/hypothesis-harness --seeds 1 2 3 4 5 6 --out results/x.json` (`--mode two|tick|bet`, `--body body|body_r2|body_r3`, `--chain` keeps one run dir across seeds, `--realtime` under flock).
