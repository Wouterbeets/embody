# Turn first, then stand

The original league often failed before the leg swing. Optimising the swing
harder also [lost to its prior](gpu/README.md#did-it-transfer). This lab
separates righting the body from launching it. **Any position is a goal,
not a result.** All experiments are in simulation.

## Three different tests

1. **GPU righting.** Generate 128 varied starts per side and prone in the
   CPU kitchen. The first 64 supply search batches, the other 64 supply
   candidate selection in the convex-hull dojo. Each trial has 760 steps at
   500 Hz. Starting from measured joints, interpolate through two evolved
   keyframes, move to a common ready pose and settle. Mutations change timing
   and the 29 non-finger joints. A lane must end face up, low and still for
   50 consecutive ticks. Invalidate non-converged lanes; stop on capacity
   overflow. Keep four options per orientation. This measures a roll, not a
   stand. Neither GPU model contains the kitchen furniture.
2. **Full-kitchen calibration.** Try the roll on new starts, then compare three
   complete policies. A shorter calibration drill allows 18 s, including the
   five-second feet-only hold. `adaptive` uses the inherited timing prior,
   quarter-turn correction of horizontal velocity and a range check. `smooth`
   adds a continuous transition near the top of the squat. `patient` uses a
   different lift, timing sequence, damping between misses and a reposition
   after repeated failures. The referee freezes **one** policy for every pose,
   ranked first by fewest invalid trials, then by successes and penalised
   time. It cannot select based on a hidden start label.
3. **Blind comparison.** Each new start gets independent baseline and candidate
   copies. Each copy must earn a continuous five-second stand in 25 s. Retries
   keep the same world, velocity, disturbances and clock. No reset after a miss.
   Reclassify the current posture to choose the next roll. Invalid simulation is
   a failure, not a retry. A pass needs ≥40 cases, ≥95% success, zero invalid
   trials, no fewer successes and a lower mean failure-penalised time than the
   original controller. Failures cost 25 s. The comparison arm uses the original
   direct recovery with the same budget, not the best possible controller.

Six synthetic lanes cover back, folded, both sides, prone and a mixed set
with continuous roll, tilt, asymmetric joint positions and initial velocity.
The seventh is a stress test on approximate contact reconstructions from the
microwave episode. The original incident-level splits are retained, but the
traps are **not** fresh evidence across campaigns. They are never marked as a
pass. The separate return-walk experiment remains the test of locomotion after
recovery. No lab result is installed automatically.

## Calibration notes

In the first 24-generation GPU search, the top hull candidates settled on
64/64 left, 60/64 right and 64/64 prone starts. On 24 new CPU calibration
starts each, the final instant was within the posture and speed bounds on
23 left, 20 right and 22 prone trials. The right-side candidate invalidated
four CPU trials. Reflecting the left motion gave 21/24 with two invalids;
we prepended that option before the controller comparison. Simply lengthening
the first two keyframes was worse on the right. The CPU check tests the
endpoint, not the GPU's dwell criterion. On a separate pilot with an earlier
left roll, smoothing the rise took sustained stands from 4/16 to 7/16. None
of these numbers is the blind stand-up result.

## Reproduce

Use the trusted local inputs from [the continuous campaign](RECOVERY.md) (`R`)
and [GPU dojo](gpu/README.md) (`G`). `U` is a fresh private working directory
outside `/tmp` with a unique systemd-safe basename. `CPU` and `GPU` are the
absolute interpreter paths described there. Start with a new seed block
for a new evaluation; the first all-pose comparison reserves 13000000–13106999.

```sh
mkdir -m700 "$U"
cp -a "$R"/{teacher,kernel,champions.json,traps.json,jepa.json} "$U/"
ln -s "$R/rig" "$U/rig"
ln -s "$G/models" "$U/models"
export OPENBLAS_NUM_THREADS=1
"$CPU" -B labs/standup/gpu/poses.py "$U"
"$GPU" -B labs/standup/gpu/rolls.py "$U" --generations 24
labs/standup/run-qualify.sh "$U" "$CPU" --base 14000000
python3 -B labs/standup/workshop.py "$U" brief
python3 -B labs/standup/workshop.py "$U" case --job gate-left
```

The CPU referee is a bounded, networkless user service. Its kernel and source
are frozen separately from the working checkout. Check `status.json`,
`home/events.jsonl`, `frozen.json`, `referee.log` and finally `results.json`.
An interruption can be resumed with the same command. The optional test with
`ALLPOSE_ROOT` checks a trace from the original 13000000 seed block only.
