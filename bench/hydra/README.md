# Hydra-1000

From the repository root, run `bench/hydra/run_tournament.py --dev --out /tmp/dev.json`
for development seeds 31, 47, 59. Freeze parameters before dropping `--dev`
for the paired evaluation on seeds 101–105. No services or training files are
needed. `go test ./bench/hydra/...` includes the held-out baseline regression.

## Trial

Each of 16, 64 or 128 organs owns eight cue-guarded specialists. Each tick
activates one uniformly sampled cue per organ. Every arm gets the same copy
of the familiar gain bank at reset, then only local cue and load before acting
and local reward and bet outcome after acting. Gains, velocities, directed
edges and transition times after reset are private. RNG draws are independent
of actions; realized loads are not. Each organ's smoothed error affects its
neighbors' next loads and targets through products and squares of three
incoming stress values. The target is current gain times load plus a hidden
pressure imbalance. For error e the reward is 1/(1+(e/0.17)²); at least 0.5
keeps the bet. The mean includes every organ and all 3,200 ticks.

Transitions jitter by up to 80 ticks around 800, 1,600 and 2,400. Familiar
calibration gives way to reflected gain drift with noisy velocity and rising
coupling, then a sign reversal and rewiring, then high coupling without wakes.
Recovery is the end of the first 32-tick post-shock window averaging at least
80% of the final 100 pre-shock ticks, or -1 if absent before deprivation.
The summary is -1 if any seed fails. A low pre-shock score makes recovery
easy; compare absolute phase scores too. Times include world and controller
steps, excluding construction, compilation and reporting. Timings vary.

## Controls and extension

`cut` freezes calibration. Each slot uses a one-step ledger model with the
kernel's 9/10 precision prior, bit surprise discount, 10-bit withdrawal,
10-tick exponential rearm, probation and five strikes. A low-want neutral
fallback is always available. This is a synchronous model, not a runtime
bridge. `monolithic` fits eight shared gains by grid search on initial banks.
`oracle` refreshes all gains every tick; `periodic` refreshes every 600 ticks
before deprivation. Neither reads targets. Both are privileged diagnostics.
All three controls appear under `scales` only. `baseline_wall` checks cut,
monolithic and oracle; `wall_proven` additionally requires an eligible arm
to beat cut by 0.25. This experiment can falsify these specific baselines,
not rule out every small adaptive program.

Register a fresh `arms.Factory` in `arms.Contestants`. Use only its calibration
copy and fixed exploration seed. `Propose` fills one action per slot, with
output in [-2.4, 2.4] and local reflex ID for attribution. `Settle` gets
outcomes in slot order. Slices are reused; copy retained data. Do not share
state across runs. The package boundary is an API, not a hostile-code sandbox.
For tissue, treat each organ as a slot, save chosen modulation credit at
proposal and reinforce on settlement. The root package is a command; see
`../field/compare.py` for the tagged binary protocol. Use a real runtime
bridge before drawing conclusions about kernel behavior.
