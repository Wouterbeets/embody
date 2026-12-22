# Stand-up distillery

Can a small learned correction beat an already working controller? This is an
offline experiment on **one phase of one skill**, not a replacement for the
whole robot. Nothing here connects to a robot, modifies a controller archive,
or changes Embody. The scripts take trusted local benchmark code and data as
inputs. Keep generated worlds, weights and traces outside this checkout.

For continuous recovery from recorded fixture jams, nested bets, visitor
intents and the walk-back drill, see [Recover, then walk back](RECOVERY.md).
For the multi-fidelity RTX 4090 screen and its independent CPU transfer test,
see [GPU dojo](gpu/README.md). For the bilateral roll library, orientation-aware
retries and blind full-kitchen qualification see [All-pose recovery](ALLPOSE.md).

## The decision

The frozen controller settles a supine 43-motor G1 and raises its legs (K1).
At the first tick of K2, copy the full MuJoCo state and the teacher's state.
Play the same launch with different durations of the leg swing. Use identical
perturbations on all branches. K3, K4, the squat-to-stand transition and the
balance reflex are shared. This isolates one decision; it does **not** rank
controllers with retries, pivots, other competing skills or different starts.

- **Teacher**: the original first direct swing, 320 ms.
- **Clone**: a 32-unit ReLU network maps phase to 43 joint targets, fitted by
  least squares to successful 500 Hz teacher commands. Same timing.
- **Fixed**: one duration, selected by training success across both rounds.
- **Residual**: a 30 → 32 → 12 → 1 network scores each candidate timing from
  29 observations and the proposed duration. The correction is to the clock,
  not an additive torque. The teacher still generates the joint targets.
- **JEPA**: same scorer, first trained to predict a learned embedding of the
  observations 240, 460 and 850 ms later. Both encoders learn jointly, with
  variance and covariance penalties against collapse. Fine-tuning retains a
  predictive loss. There is no future input to the deployed network. This is
  a new action-conditioned model, not the live monitor's `action_gain`.
- **Refined**: repeat JEPA training with a second round of simulation search.
  Add 250/270/290 ms around the two most successful coarse timings on the
  first 64 training starts. This arm gets **more data**. This is local grid
  search, not an evolutionary optimiser.
- **Distilled**: refined timing with the neural joint-target generator.

One kitchen layout (OpenDrawer, seed 42), randomised starts: yaw ±0.78 rad,
8 joint offsets within ±0.045 rad, sliding friction ×0.83–1.17, motor output
×0.94–1.0, and a 60 ms horizontal pelvis force between −22 and 22 N after
launch. These are controlled perturbations, not independent kitchen layouts.
All policies see only rounded robot observations. The scorer separately
requires valid uninterrupted physics, height ≥0.65 m, upright ≥0.85, each
foot ≥20 N on the floor, combined ≥150 N and <5 N other support. Warnings,
invalid motion and falls fail the branch. One attempt; stand by four seconds
after K2 and hold for one second during search, five seconds on the test.
A fall here means dropping below 0.45 m or 0.45 upright after reaching
0.65 m and 0.85 upright. Failure to rise is not counted as a fall.

## Automated multi-pose league

`run-league.sh` runs a separate, bounded experiment on a Linux user service.
No LLM, network or GPU is needed. It never installs anything in the running
kitchen. Six CPU workers by default, six cores of quota, 5 GiB memory limit,
80 minutes per invocation. Results stay local. `ROOT` must have a unique
systemd-safe basename; use paths outside `/tmp` (the service has a private
`/tmp`). Use the original, pre-canary teacher, not the live workspace.

```sh
# From the repository root, after the single-swing experiment below.
# SIM, FIT, OUT and RUN are absolute paths. Use a fresh seed block per run.
ROOT=$HOME/.local/state/standup-league-01
mkdir -m700 -p "$ROOT/teacher"
ln -s "$OUT/rig" "$ROOT/rig"
cp "$OUT/jepa.json" "$ROOT/"
cp "$RUN/archive/r034/"{prim_spec,prim_interp,prim_balance_reflex,rung_kip_up,rung_balance,rung_roll_supine}.py "$ROOT/teacher/"
labs/standup/run-league.sh "$ROOT" "$SIM" "$FIT" --base 3000000
python3 -B labs/standup/league_status.py "$ROOT"
# To pause: systemctl --user stop "$(basename "$ROOT")"
# To resume: repeat the launch command with identical inputs and options.
```

The launcher freezes the lab source on the first invocation. A lock prevents
concurrent writers. The manifest checks source and input digests and run
parameters. Each start commits atomically; an interruption can lose in-flight
starts, not the completed ones. Use a new root and non-overlapping seed block
(spaced by at least 400,000) to change a run. Check `run.log` and the user
service state if `status.json` stops advancing.

1. **Spawn.** Vary place, yaw, limb angles, friction, motor strength and a
   push. Let gravity act for 160 ms, then classify back, curled back, prone,
   left or right side from the measured torso axes and knees. Reject intersecting
   starts and resample the requested pose before any policy acts. Record draws.
   This is stratified sampling in one kitchen, not a natural fall distribution.
2. **Evolve.** Per pose, six candidates race on ten matched starts in each of
   six generations. Retain two elites and recombine and mutate roll style,
   roll rate, settling wait, first leg lift duration, swing timing and rise
   rate. Rank by one-second stands first, then invalid motion, speed with
   15 seconds charged for every failure, falls and partial progress. Starts
   change each generation. Search winners are not held-out results.
3. **Distil.** For each winner, play seven swing timings from each of 96 new
   starts that reach K2. Fit a shared and up to five specialist pairs of tiny
   networks (plain and JEPA-assisted). Skip under-supported fits. Check portable
   vs NumPy choices and list only matching selectors in `bank/index.json`.
   Evolution governs setup and roll. Neural decisions are still limited to K2.
4. **Select and veto.** Compare end to end, counting every failed roll. Freeze
   one candidate per pose after 20 two-second evaluation starts. On 40 fresh
   starts require five seconds of independent support. For a research pass
   require ≥80% success, zero invalid trials, no fewer successes and lower
   failure-penalised time than each of the teacher, fixed 270 ms, and previous
   range-guarded timing network. The previous arm is not the full live loop.
   The blind audit may veto, never reselect. A pass is not authorisation for
   deployment. `results.json` records all arms; `gate.json`, `champions.json`
   and the bank identify the selected controller. The threshold is a practical
   screen, not a statistical guarantee of robustness.

## First paired run

128 training starts × 9 durations (1,152 branches), 32 development starts ×
6 durations, then 64 untouched starts with the weights frozen. The seven
arms needed 377 unique test rollouts. The denominator is **64 starts**.

| Policy | Five-second stands | Invalid | Falls after rising | Wins / losses vs teacher |
|---|---:|---:|---:|---:|
| Teacher, 320 ms | 11 | 6 | 0 | — |
| Neural clone, 320 ms | 10 | 5 | 0 | 1 / 2 |
| Best training constant, 270 ms | 36 | 1 | 2 | 30 / 5 |
| Learned timing | 42 | 0 | 2 | 34 / 3 |
| JEPA-assisted timing | 43 | 0 | 3 | 35 / 3 |
| Refined grid + JEPA | 41 | 1 | 3 | 34 / 4 |
| Refined timing + neural clone | 41 | 1 | 2 | 33 / 3 |

A useful correction, not a demonstrated JEPA advantage. JEPA beat the plain
network on six starts and lost on five. Against constant timing it won ten
and lost three (two-sided paired sign test p=0.092). Even a clone with maximum
joint-target error of 0.00151 rad on its training demonstrations changed the
outcome on three starts. The tuned constant failed the separate unperturbed
pilot (0.384 s); both learned selectors and the teacher held five seconds.

On the eight test starts where both JEPA and teacher succeeded, JEPA reached
strict support a median 61 ms earlier. The main gain is fewer failed first
attempts, not faster individual motions. The 1,401-parameter selector took
~13 µs median using NumPy on the test machine. Its standard-library export
matched all 224 train/dev/test decisions (~52 µs median on Python 3.14).
No online promotion: three teacher wins were lost, and the exercise excludes
prone starts, obstacle recovery, the live dispatcher and full task completion.

## Reproduce

Use Linux with Python 3.11, the benchmark's MuJoCo 3.3.1 / RoboCasa / robosuite
environment (`SIM`) and a CPU PyTorch 2.6 environment (`FIT`). Both need NumPy;
they can be separate. Set `WORLD` to the `bench/robocasa` directory from
`lab/hand-receipt` (`20e254e`) and `RUN` to a **trusted** Kitchen42 generation 2
archive containing `kit/sim_env.py` and `archive/r034/`. Only five modules
from that revision are needed: `prim_spec`, `prim_interp`,
`prim_balance_reflex`, `rung_kip_up`, `rung_balance`. These inputs and the
licensed kitchen assets are not distributed here. The export requires enough
temporary space for the compiled kitchen (~468 MiB). Use a disposable working
directory; point `OUT` at a new private directory. From the repository root:

```sh
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
LAB=$PWD/labs/standup
T=$RUN/archive/r034
mkdir -p "$OUT" && cd "$OUT"
"$SIM" -B "$LAB/test_lab.py"
"$SIM" -B "$LAB/export.py" "$WORLD" "$RUN/kit" rig
trial() { "$SIM" -B "$LAB/trials.py" rig "$T" "$@" -j 4; }
trial train.jsonl --split train -n 128
trial dev.jsonl --split dev -n 32
trial extra.jsonl --split train -n 128 --durations 250 270 290
"$FIT" -B "$LAB/fit.py" train.jsonl dev.jsonl policy.npz --extra extra.jsonl
trial test.jsonl --split test --policy policy.npz --hold 5 -n 64
"$SIM" -B "$LAB/report.py" policy.npz test.jsonl > results.json
trial nominal.jsonl --split pilot --policy policy.npz --hold 5 -n 1
"$SIM" -B "$LAB/policy.py" policy.npz jepa jepa.json train.jsonl dev.jsonl test.jsonl
```

`export.py` checks the fast PD stepper against 100 steps of the complete
world before marking the cache ready. `trials.py` uses disjoint seed ranges
and refuses to overwrite an output. Identical action sequences on the same
start share a rollout, not an extra vote. `fit.py` rejects mismatched starts
on refinement. `report.py` checks the weights and choices against the trial
log and counts paired wins/losses per seed. Its inference timings omit physics,
feature extraction and I/O. The final command exports a **single** timing
selector as data and checks its decisions against NumPy. `swing.py` needs
only the Python standard library. Load `Swing(path)` once, call
`choose(features(state))` once on entry to K2, convert milliseconds to
seconds, and latch the result through K2. Test this in isolation before any
integration. No policy is automatically promoted.

## Optional canary in a continuous simulation

`Canary(path, digest)` in `swing.py` loads a single JSON export by SHA-256.
Call `watch(state)` on each observation. At **entry** to K2, call
`select(state, strategy, baseline_seconds)` once and latch the return value
until the next launch. Do not call it on every tick: the second call is a
retry and returns the baseline. The guard uses the six coarse JEPA timings,
not the refined grid. It skips pivots, invalid observations, clearance below
0.4 m and inputs more than 3.5 scaled units from the training mean. The
largest deviation on the 128 training starts was 2.72 after rounding up.

A change to timing is a trial. A second direct trial requires 500 consecutive
observations of upright, loaded posture. Two consecutive trials with no such
streak within 2,500 world ticks disable the selector for this controller
process. This is a **recovery proxy**, not proof of feet-only standing or of
causality. Reinstallation resets these guards. `K2 ready` means loaded,
`skip` means baseline, and `select` logs the proposed timing; verify the
actual trajectory and contact evidence separately. Restoring the previous
kip-up module removes the trial without reverting unrelated skills.

`python3 -B labs/standup/audit.py "$RUN" r040` reads the selected revision's
stderr and sampled **applied** left knee targets, not intended commands. A
match requires at least six valid, advancing samples with RMSE below 0.01 rad
and less than one third of the baseline error. This assumes the original K1/K2
knee targets (0.34 → 2.72 rad) and 500 Hz cadence. Missing data or jitter can
make this inconclusive. Even a match only verifies timing, not standing.
