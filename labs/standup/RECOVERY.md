# Recover, then walk back

The question is whether a body can finish a job after an unsuccessful attempt
changes its starting conditions. This lab uses **one uninterrupted MuJoCo
world per endurance drill**. Evolution and paired comparisons are independent
copies, not extra lives for the evaluated controller. No script writes to the
source run or installs a policy. No language model is invoked by the worker.

## A visitor's interface

Use an isolated, trusted `ROOT` (not a personal event log). From the repository:

```sh
python3 -B labs/standup/workshop.py "$ROOT" brief
python3 -B labs/standup/workshop.py "$ROOT" ask --focus trap \
    --note 'Find which fixture prevents escape; compare against a fresh fall.'
python3 -B labs/standup/workshop.py "$ROOT" case --job evo00-trap
python3 -B labs/standup/workshop.py "$ROOT" give > receipts.json
SELF_HOME="$ROOT/home" python3 -B "$ROOT/kernel/local.py" view practice
```

A fresh visitor sees open intents, pending work, focus, recent wakes and the
last receipt per pose. `ask` leaves a note for the next decision boundary. It
is imported as an intent by the single writer. The optional typed focus
(`trap`, `left`, `right`, `prone`, `back`, `folded`) changes proposal weights,
adds four matched practice starts, and widens mutation in that lane. Prose is
for the next visitor; it is **not** executed as code. `case` verifies the batch
against its receipt and locates a failed trajectory. `give` exports testimony,
not permission to execute the referenced artifacts. The report and model files
stay in the experiment directory. `status.json` is a progress hint only; check
the user service and `run.log` if it goes quiet. Do not write to the log with
a second CLI during training.

## What the kernels do

The launcher copies neither logic into a larger kernel. It uses the original
`Self`/`LocalRuntime` and `embody.Loop` shipped as frozen inputs:

- `Self.learn` imports contact provenance as an account. The orchestrator
  declares mission/review intents and installs `propose` and `practice` views.
  `Loop.tick` chooses among eligible jobs; a bet is durable before work starts.
  Only the resulting physical or training evidence settles the job. Misses
  leave `embody.wake` and pose-specific inspection intents. A visitor can
  sleep through all of this. A wake is a signal, not a paid model request.
- An outer circuit bet remains pending across navigation and many recovery
  bets. The inner loop weighs neural preferences against demonstrated success;
  a failing motion loses its turn before another is tried. A kept rise does
  not settle the circuit. Sampled observations, decisions, outcomes, and
  continuous world ticks are kept with each independent branch, not merged
  into one misleading timeline.
- The log indexes completed batches by digest. Each receipt triggers a cold
  fold and checks pending bets, scores, intents and the arrival view. Live
  `choose()` also materialises neutral priors for unchosen proposals; the
  adapter restores these from the recorded proposal slate. No kernel edits.
  Branch files and frozen input artifacts are necessary for physical replay;
  the receipt log alone cannot reconstruct the physics. Interrupted work
  resumes from complete branch files, never by sending commands to the source.

## Where the starts come from

`traps.py` mines valid sampled states in a long floor episode, retaining
measured robot/fixture contacts above 1 N from the host contact log. It
reconstructs pelvis pose and velocity and all 43 joint positions and velocities
in the corresponding task and seed, **without** moving the robot away from the
fixture. A held-command 20 ms probe must reproduce robot/fixture body contact,
with ≤25 mm initial hand/foot error, ≤12 mm next pelvis error and ≤0.25 rad
maximum joint error. Reject incompatible cases. Match the saved geometry name
map. The probe checks compatibility, not exact replay: movable fixtures,
solver state and intervening 500 Hz commands were not fully recorded.

The first microwave import (seed 442, through tick 8,314,143) retained 222 of
282 candidate windows in **eight** falls. Training, qualification and audit
use four, two and two disjoint falls. These are correlated snapshots, not
222 independent incidents. The largest jam belongs to training. An audit of
only two held-out fixture incidents is diagnostic and can never confer a pass.
The other five lanes use the stratified pose generator on this kitchen.

## Training and verification

1. Evolve eight recovery programs per lane. Each can alter two roll keyframes,
   the finishing pose, all four kip keyframes, timings, escape duration, and a
   bounded 8 → 8 → 4 neural correction to ankle and waist targets. Diverse
   initial motions come from the prior trajectory library. Mutations cover the
   29 body joints, not fingers. The incumbent direct launch remains a control.
2. Every five generations and at the end, run 60-second continuous practice
   circuits. A failed move has physical consequences: retry from the resulting
   state, preserving the clock and pending goal. Up to two failed states per
   circuit are copied with the integration state, applied target and plant
   parameters. Later generations rehearse these on **other** bodies. The
   running parent is never restored. A clock jump, solver fault or invalid
   motion fails the case.
3. Distil whole-motion choices from matched starts. Compare a plain neural
   router to a joint-embedding router that also learns an action-conditioned
   0.5 s forecast. A frozen choice is made per lane on separate two-second
   qualification trials. The router chooses among complete trajectories;
   it cannot see simulator parameters, future observations or the referee.
4. On unseen starts require five seconds of strict support, get to the home
   mark, travel 0.8 m out and return to it. Each arrival requires settling
   within 0.2 m with 0.5 s strict support. No second start on falling; the
   80 s clock keeps running. Compare to the teacher from identical starts.
   Charge 90 s for failure. Require ≥32 starts, ≥80% completed circuits,
   zero invalid cases, no loss in completions and lower penalised time. No
   live promotion. Audit and practice circuits sample the body every 125 ticks,
   hash targets, actual controls and physical states every tick, verify nested
   settlements and rerun the first branch of each batch on a separate copy.

## Launch a new run

Use the benchmark environments in [README.md](README.md). `PREVIOUS` is a
completed first league, `RUN` the original 500 Hz recording, `SELF_SRC` the
reference Python implementation directory. Only use trusted code and data.
`ROOT` must be a new private directory outside `/tmp` with a unique systemd
unit basename. Choose a new seed range for a new experiment. Never tune on
old audit cases or call another split of the same two falls new evidence.

```sh
mkdir -m700 -p "$ROOT" "$ROOT/kernel"
cp "$SELF_SRC"/{self,local}.py embody.py "$ROOT/kernel/"
cp -a "$PREVIOUS/teacher" "$ROOT/teacher"
cp "$RUN/archive/r034/"{prim_gait_walk.py,prim_gait_turn.py,rung_corridor.py,loco_params.json} "$ROOT/teacher/"
cp "$PREVIOUS/"{champions.json,jepa.json} "$ROOT/"
"$SIM" -B labs/standup/export.py "$WORLD" "$RUN/kit" "$ROOT/rig" --task OpenMicrowave --seed 442
"$SIM" -B labs/standup/traps.py "$ROOT" "$RUN" --through 8314143
labs/standup/run-campaign.sh "$ROOT" "$SIM" "$FIT" --generations 24 --seed 8000000
PYTHONPATH="$ROOT/kernel" RECOVERY_ROOT="$ROOT" "$SIM" -B -m unittest discover -s labs/standup
```

The user service has no network, no GPU, six cores of CPU quota, 5 GiB RAM
and a four-hour cap per invocation. Stop with `systemctl --user stop
"$(basename "$ROOT")"`. Repeat the identical launch to resume the frozen
source. `home/events.jsonl` is the authoritative job history, `trials/` the
case files and controller definitions, `results.json` the end-to-end verdict.
An interrupted simulation branch is recomputed from its independent start;
there is no claim of seamless continuation across a killed simulator process.
