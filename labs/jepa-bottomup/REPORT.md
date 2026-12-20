# Bottom-up LeJEPA on the 12-DOF warehouse humanoid (zero LLM in the loop)

## Headline

On 8 matched seeds with 1200 s of simulated life per robot, we froze each arm's deployed controller and scored it on held-out poses and faults (seeds 9001-9010, 20 s each). Standing counts only from independent MuJoCo contact data: feet only, any other body part touching the floor is rejected.

| arm | deployed controller | feet-only s / 20 | longest feet-only s | trials ≥ 10 s | full 20 s trials | falls / trial |
|---|---|---|---|---|---|---|
| A random babble (OU torque noise) | babble | 1.99 ± 0.00 | 0.12 | 0/80 | 0/80 | 19.4 |
| B LeJEPA + pessimistic CEM / Fitted-V + spinal actor | latest actor | 9.78 ± 2.04 | 0.89 | 0/80 | 0/80 | 12.5 |
| C B + latent frontier (Go-Explore) + embody bet ratchet | ratchet incumbent | 13.11 ± 2.25 | 2.08 | 0/80 | 0/80 | 8.3 |
| D C × 8-robot zero-LLM swarm | ratchet incumbent | **19.40 ± 0.65** | **16.72** | **67/80** | **45/80** | 0.8 |

All differences are paired by seed: B > A 8/8, C > A 8/8, C > B 7/8 (sign p = 0.07), and D > C 8/8 (sign p = 0.008) on feet-only seconds. On longest feet-only interval, D − C is +14.6 ± 3.3 s.

We then re-scored the same frozen controllers on 20 fresh seeds (9101-9120) that no part of development ever touched. The numbers held:
- D: 19.34 s, 137/160 trials ≥ 10 s and 70/160 full 20 s.
- C: 13.14 s, 0/160 trials ≥ 10 s.
- B: 9.78 s.
- A: 2.06 s.

There were zero non-finite values or NaN events in training or eval. The learned arms B, C and D had zero non-foot-contact ticks while upright across all 960 of their held-out and fresh-seed trials. Babble had 0.8 non-foot-contact ticks per robot on the held-out seeds.

The swarm reaches sustained unsupported standing (≥ 10 s) in 86% of fresh trials. It stands the full 20 s in 44% of them, while carrying a knee derate of 0.45-0.6 gain on one leg that the world injects at t = 0.

The single-robot arms do **not** reach sustained standing: their longest feet-only interval is about 2 s. A handwritten 100 Hz PD hold on the initial pose is not an arm and has no learning, but it still stands 20/20 fresh trials. Domain knowledge still beats everything learned here.

## What was built (`labs/jepa-bottomup/`)

| file | role |
|---|---|
| `vendor/world.py`, `vendor/model.py`, `vendor/stand_core.py` | Byte-identical copies of `science:bench/robo/*` at science `37e4620` (world.py sha256 `f4faf8f7…`, model.py `66280330…`). The same files are used by `labs/robo-swarm50`. |
| `body.py` | Steps `LiveHumanoid` in-process on simulated time: the same 500 Hz physics, faults, resets and firmware schema changes, but faster than real time. Decodes all three telemetry schemas into one 35-d vector. Its `Scorer` reads `data.contact` directly: a tick counts as standing only if pelvis z > 0.80, \|roll\|,\|pitch\| < 0.35, at least one foot touches the floor and **no non-foot geom touches the floor**. The learner never sees the scorer. |
| `bujepa.c` (C99, `-O3 -march=native`) + `bujepa.py` (ctypes) | The learner, described below. |
| `life.py` | One robot life for arm A/B/C/D: matched seed, fixed sim budget, embody bet ratchet, swarm exchange, then frozen evaluation. |
| `bench.py` | Paired multi-seed orchestration, plus reference controllers. |
| `aggregate.py` | Per-arm tables and paired sign tests. |
| `reeval.py` | Re-scores frozen deployed actors on fresh seeds. |

### Learner

- **Encoder:** `enc: 35 → 64 tanh → 16`, shaped toward N(0, I) by exact 17-knot Epps-Pulley **SIGReg** with 16 random directions per step and λ = 0.5. There is no EMA target, no stop-gradient and no negative pairs.
- **Dynamics:** an **ensemble of K = 3 residual predictors**, `ẑ' = z + pred_k(z, a)`, each `28 → 64 tanh → 16` with its own init and a bootstrap mask of 0.8. They are trained jointly with the encoder, online, only on `(s, a, s')` transitions where the action was actually applied and every value is finite.
- **Reward and value:** a homeostatic drive computed from telemetry alone: height deficit, tilt, angular rate and foot contact, `r = exp(-c/2)`, with 0 and done on a fall. It is read out by ridge regression on `[z, tanh(Rz + c), 1]`. **Fitted-V** uses the same features: a Cholesky solve and 8 Bellman iterations every 100 steps, γ = 0.98 per 10 ms.
- **Planner:** **pessimistic latent CEM** (H = 4, 32 samples × 2 iterations). Each ensemble member rolls its own latent trajectory, and a plan is scored by `mean_k − β·std_k` with β = 1, plus an **epistemic curiosity** bonus `η·Var_k[ẑ]·LP(cell)`. LP is a learning-progress factor per latent cell (0.1 + 0.9 × relative drop of a fast vs slow error average), so regions whose error never falls (noise, contact seams) earn little bonus.
- **Spinal actor:** `35 → tanh(L·s + b + W2·tanh(W1·s))`, about 6 µs per forward pass. It runs alone at 100 Hz when deployed. It is trained by advantage-weighted imitation of applied actions, using Fitted-V advantage. A model-gradient term exists (`qw`) but is set to 0; see the development notes.
- **Prequential honesty:** every transition is scored *before* it is pushed into replay. We track prediction error against persistence (`z' = z`) and against a shuffled action drawn from replay, separately.

### Latent frontier (C, D)

Each visited state is archived in a cell keyed by time since reset (0.25 s buckets) and the signs of three latent dimensions. The archive keeps the highest-drive state per cell.

After each reset, one of the two deepest frontier layers is picked, weighted by `1/√(1 + visits)`. The planner then runs goal-conditioned toward `enc(s_frontier)` with β = 2 and no curiosity until that depth is reached ("go"), then switches to curiosity-driven pessimistic exploration ("explore").

The transitions of the six longest episodes form an elite buffer. Half of each actor batch comes from it, which trains the spinal actor to reproduce the frontier trajectories. There are no scripted gait phases, no reference pose and no PD layer; the action is raw torque.

### embody bet-gated weight ratchet (C, D)

This uses `embody.Loop` from the kernel, imported unmodified, every 60 s of sim:
1. The proposal `self:r<k>` (`act: install candidate`, `expect: {verified_gain: true}`) goes through `Loop.choose`.
2. The chosen candidate is verified physically: actor alone, 2 verification seeds × 6 s. These seeds are 7000 + 10·seed + j, disjoint from eval.
3. `Loop.observe` settles the bet. If kept, the candidate is promoted. If missed, the live actor is **rolled back** to the incumbent.

Every step is appended with `self hear` as `embody.step` / `embody.wake` events in the robot's own lab-local self home (`<run>/<arm-seed>/self/events.jsonl`), in the format `Loop.replay` reads. Verification time comes out of the same sim budget, so B, C and D each get exactly 1200 s.

### Swarm (D)

The 8 robots run concurrently on the same seeds as the 8 isolated C robots, and use identical code. At each round end, every robot:
- writes its two longest episodes (≤ 2000 transitions) and its incumbent weights to `exchange/`;
- announces them with `self hear` as a `swarm.share` event (file, sha256, verified score) in a shared lab-local self home (`<run>/swarm/self/events.jsonl`, 128 events);
- waits for all 8 shares of the round, checks each sha256, and imports peers' transitions into its replay and elite buffer (about 73.6k imported per robot over the life).

A peer's checkpoint becomes a competing `peer:<robot>` proposal in the next bet whenever the peer's reported verified score beats the robot's own incumbent.

## Integrity rules (research.md §5) and how they were applied

- **Feet-only standing from independent contact data.** The `Scorer` reads MuJoCo contacts, not the telemetry `contact` flags. Upright ticks with non-foot floor contact are rejected and counted (`upright_nonfoot_contact_ticks`). Only the babble arm produced any: 0.8 per robot, out of 80 trials.
- **Prediction error vs persistence and vs shuffled actions, separately.** See the next table, with life means over about 62k-80k transitions per robot.
- **Matched seeds and initial poses.** All arms share seeds 1-8. That fixes the init-pose noise, the fault schedule (including the t = 0 knee derate) and the learner init. Eval uses fixed seeds 9001-9010 with world-matched poses and faults, then fresh seeds 9101-9120. Repeating a life is bitwise deterministic: the same deployed-actor sha256 and an identical episode list (checked on C seed 3).

| arm | pred MSE | persistence MSE | shuffled-action MSE | competence = 1 − pred/persist | action_gain = 1 − pred/shuffled |
|---|---|---|---|---|---|
| A | 0.0049 | 0.0192 | 0.0095 | 0.744 | 0.468 |
| B | 0.0050 | 0.0123 | 0.0111 | 0.588 | 0.525 |
| C | 0.0054 | 0.0264 | 0.0376 | 0.730 | 0.726 |
| D | 0.0052 | 0.0192 | 0.0272 | 0.722 | 0.791 |

These are latent-space errors in the learner's own encoder space, as in `jepa_predict`. Every arm beats both baselines.

Babble has the highest competence: random torques make big, easy-to-predict moves. So **competence does not rank controllers**; A has the best forecasts and the worst movement. action_gain rises with standing ability, but that is association, not proof that the action caused the outcome.

## Reproduce

```sh
cd labs/jepa-bottomup
PY=~/self-autonomous-agent/examples/mujoco-bench/.venv/bin/python   # mujoco 4.0.1, numpy 2.5.5; gcc builds build/libbujepa-<sha>.so on first import
$PY -B bench.py --tag smoke --seeds 1-2 --budget-s 40 --eval-s 5 --jobs 8 --set round_s=20          # ~25 s
$PY -B bench.py --tag paired1200 --arms ABCD --seeds 1-8 --budget-s 1200 --eval-s 20 --jobs 32      # 763 s wall on 24 cores
$PY -B bench.py --tag abl-C-noratchet  --arms C --seeds 1-4 --budget-s 1200 --jobs 4 --set ratchet=0
$PY -B bench.py --tag abl-C-nofrontier --arms C --seeds 1-4 --budget-s 1200 --jobs 4 --set frontier=0
$PY -B bench.py --tag abl-B-nobeta     --arms B --seeds 1-4 --budget-s 1200 --jobs 4 --set beta=0.0 --set beta_go=0.0
$PY -B bench.py --tag abl-B-noeta      --arms B --seeds 1-4 --budget-s 1200 --jobs 4 --set eta=0.0
$PY -B bench.py --tag abl-B-nosigreg   --arms B --seeds 1-4 --budget-s 1200 --jobs 4 --set lam=0.0
$PY -B reeval.py results/<paired1200 run> results/<abl runs…>                                       # fresh seeds 9101-9120
```

The main run was produced before three later additions, none of which changes the behaviour of its arms:
- the `frontier` / `ratchet` ablation switches (default 1);
- the 300 s swarm-barrier timeout (was 900 s, never reached);
- the PD-hold reference, which `references()` adds to an existing run.

Committed evidence is in `results/20261220T200541Z-paired1200/`:
- `summary.md` / `summary.json`: all paired tests;
- `references.json`;
- `reeval_fresh_seeds.{md,json}`;
- per robot, `life.json` (timeline, ratchet log, every episode), `deployed_actor.npy` and the embody event log;
- `swarm/self/events.jsonl`.

The `exchange/` blobs (about 30 MB) are not committed; they are regenerated deterministically. Ablation summaries are in `results/*abl-*/`.

## Ablations

These use seeds 1-4 at the same 1200 s budget, paired against the same seeds of the main run. The metric is the deployed actor's feet-only seconds out of 20 on eval seeds 9001-9010; fresh-seed re-evaluation agrees within 0.2 s.

| ablation | full | ablated | per-seed Δ feet-only s | verdict |
|---|---|---|---|---|
| B without SIGReg (λ = 0) | 9.63 | 2.85 | −7.4, −8.7, −2.9, −8.2 | Latent collapse: competence −0.001, action_gain 0.016. **Worse than zero torque (4.77).** |
| C without latent frontier | 13.06 | 10.41 | −2.4, −0.8, −4.7, −2.7 | The frontier is the largest single-robot gain. |
| C without ratchet (deploy latest) | 13.06 | 11.99 | −0.3, −0.1, −1.4, −2.5 | The ratchet helps a little: 4/4 on feet-only, mixed on longest interval. |
| B without pessimism (β = 0) | 9.63 | 12.17 | +1.7, +2.2, +4.6, +1.8 | **Negative result:** pessimism hurt. |
| B without curiosity (η = 0) | 9.63 | 11.70 | +1.6, +2.3, +2.2, +2.2 | **Negative result:** curiosity hurt. |

## References (not arms; fresh seeds 9101-9120)

| reference | feet-only s / 20 | longest s | full 20 s |
|---|---|---|---|
| zero torque | 4.72 | 0.29 | 0/20 |
| `stand_core` scripted reflex (science), run at 100 Hz zero-order hold | 12.89 | 1.35 | 0/20 |
| handwritten PD hold on `INIT_Q`, kp = 3, kd = 0.1, 100 Hz | 20.00 | 20.00 | 20/20 |

Zero torque scores 4.7 s because each 0.5 s reset is followed by about 0.3 s of collapse that still counts as standing. That is why **longest interval and full-trial counts are the meaningful standing metrics**, and why total feet-only seconds overstates B. `stand_core` is tuned for 500 Hz and is unstable at 100 Hz.

## Development history

- **Torque, not targets.** A PD hold on the initial pose stands indefinitely at 500 Hz. Any joint-target action space would therefore make standing trivial, so actions are raw torque.
- **100 Hz control.** Zero-order-hold torque PD falls within 1-3 s at 50 Hz and stands at 100 Hz, so the actor and model run at 100 Hz (5 physics ticks per decision).
- **Tuning on arm B.** Budget 300 s, 2 seeds, 10 s eval trials on the eval seeds:
  - training world and actor every step instead of every other step;
  - setting the model-gradient actor term `qw` from 1 to 0, because the actor trained with the Q-gradient fell faster than zero torque (1.2 vs 2.3 of 10 s).
- **Selection leak.** That tuning looked at seeds 9001-9010, which is why every deployed controller was re-scored on fresh seeds 9101-9120. The result was unchanged within 0.3 s per arm.
- **Bugs fixed before the main run.**
  - `actor_every = 1` silently disabled actor training (`step % 1 == 1`). It was found because four runs gave bit-identical actor scores.
  - Lives over 20 minutes crashed on the world's scheduled firmware updates (telemetry schemas 2/3). `body.canon` now decodes all three; schema 2 matches schema 1 exactly, schema 3 to within 3.8e-5 (degree rounding).

## Negative results and bottlenecks

1. **Single robots do not stand.** B and C never reach 10 s in 320 fresh trials; C's longest is about 2 s and its episodes go from 0.87 to 1.71 s over the life. The learned controllers are still well below a two-line PD hold.
2. **Pessimism and curiosity, as configured, cost performance at this budget.** With β = 1 and η = 2, removing either made B better on 4/4 seeds. Nothing in the data shows the agent exploiting model hallucinations. The disagreement penalty seems to make it timid, and the curiosity bonus spends falls on novelty. Both need a schedule, such as annealing η or a smaller β, before they can be claimed.
3. **The planner is worse than the actor it teaches.** Deployed MPC scores below the distilled actor for C and D (D: 14.9 vs 19.4). Distillation smooths noisy CEM plans, and a 40 ms horizon plus a linear-feature value is a weak planner.
4. **The swarm's checkpoint channel was inert.** No `peer:` bet was ever chosen: own and peer bets tie at the same score, and the robot's own proposal is listed first. D's gain therefore comes from **shared elite transitions only**: each robot imports about 73.6k peer transitions, about as many as its own ~76k. All 8 D robots deploy different weights (8 distinct sha256).
5. **"Swarm" is not yet separated from "more data".** A D robot learns from about 2× the transitions of a C robot, and the imported half is all elite. Following research.md §3 (inheritance vs more attempts), the missing control is an isolated robot with the same total data: one robot given 8 × 1200 s, or C given the swarm's elite data replayed from a log without live peers.
6. **The ratchet saturates.** D's verification score reaches the 6.0 s maximum (2 seeds × 6 s) by round 11-15, after which no candidate can win a bet. A longer or adaptive verification window is needed to keep improving.
7. **Faults are limited to the opening of a life.** In 1200 s, only the world's random faults (about one per 4 minutes) and its firmware changes are seen in training. Eval covers the t = 0 knee derate only, since the first random fault comes at ≥ 30 s. Shoves, ice and polarity flips in eval are untested.

## Next (subgoals, not done here)

- Run the data-matched isolated control for D (point 5), and break the checkpoint/data tie in the swarm bet (point 4).
- Anneal curiosity and pessimism, and re-run B/C on 8 seeds.
- Use longer or adaptive verification windows so the ratchet keeps discriminating.
- Evaluate the frozen D actors in 60-120 s trials with shoves, ice and polarity flips, through the live 500 Hz socket world.
