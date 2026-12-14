# Hydra-1000

From the repository root, run `bench/hydra/run_tournament.py --dev --out /tmp/dev.json`
for development seeds 31, 47, 59. Freeze parameters before dropping `--dev`
for the paired evaluation on seeds 101–105. No services or training files are
needed. Omit `--out` to print the tables only. `go test ./bench/hydra/...`
includes the held-out baseline regression. `bench/hydra/run_tournament.py
--bridge-only` runs the tissue and ledger integration tests under the race
detector. The runner overlays `testdata/bridge_test.go` into the root command
at build time under `-tags embody_field`; it never edits the kernel.

## Tier 1 (primary, top-level JSON)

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
easy; compare absolute phase scores too. T50 uses the same window but targets
the midpoint between the first eight shock ticks and the pre-shock mean. If
there was no drop it need not measure recovery. Times include world and controller
steps, excluding construction, compilation and reporting. Timings vary.

## Tier 2 (stress test, `tier2` in JSON)

The world and schedule are paired to Tier 1. A separate random stream encodes
each of three cue bits as ±1 with an unknown per-organ, per-channel offset
uniform on [-1.2,1.2] and independent Gaussian noise (SD 0.55). Mode is -1.
Bit order and polarity are public; thresholds must be inferred. Adaptive
arms use the same online running means, classifying before updating. Static
controls threshold at zero. Each paired actuator receives 22% of its partner's
simultaneous command in addition to its own. Stress stays local, but the only
feedback is the four-organ mean reward and whether that mean reached 0.5.
This preserves the global score. Privileged periodic and oracle controls also
get clean cues and invert the actuator mixing before clipping. Neither is an
eligible arm. The Tier 2 gate is computed independently.

## Controls and search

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

Scale counts organ × cue niches, not total parameters or internal candidates.
At 1,024 niches there are 128 simultaneous actions. Use only the calibration
copy and fixed exploration seed (9173). `Propose` fills one action per slot, with
output in [-2.4, 2.4] and local reflex ID for attribution. `Settle` gets
outcomes in slot order. Slices are reused; copy retained data. Do not share
state across runs. The package boundary is an API, not a hostile-code sandbox.

* `xcs_ga`: four competing load-interval rules per niche. Discounted precision
  times estimated return selects parents by tournament. Recombine interval
  endpoints and gains, mutate and replace the weakest rule.
* `es_spsa`: simultaneous random signed probes on active gains. Pair opposite
  probes at successive visits, not counterfactual world queries. The loss
  (1/reward−1) × 0.17²/load² uses the public scoring law. On Tier 1 it is
  squared normalized error, so a half-gradient step can locate a stationary
  quadratic optimum in one pair. This advantage disappears with regional
  credit. The step is bounded and probe radius adapts to movement.
* `bandit_thompson`: five Gaussian reward posteriors per niche, discounted by
  local surprise. Population EWMA surprise increases sampling variance. Weak
  specialists are refreshed around the played gain on poor returns.
* `swarm`: a replicator-mutator filter over competing gain and motion
  hypotheses, with a learned sparse actuator correction. See below.
* `embody_field`: real tissue per four-organ region (32 cells), one slot per
  organ. Regional partition bounds pair cost. A positive unit drive is modulated
  through the real output membrane and mapped to a signed gain correction
  2 × (drive−1), allowing sign changes. Load drives sensation. Precision weights
  trust, only chosen cells earn bet credit and endTick runs harmony evolution
  (one trial every eight ticks per region). No separate GA or reward optimizer.

Two dev settings per original learner, same setting across tracks and sizes. Mean
of both 1,024 scores on 31/47/59 selected the second in every case:

| arm | parameters | first → frozen | joint dev score |
|---|---|---|---|
| XCS | gain mutation SD, child value, update | .10/.65/.55 → .15/.45/.30 | .309 → .331 |
| SPSA | base radius | .012 → .035 | .564 → .566 |
| Thompson | base sampling SD | .16 → .10 | .378 → .397 |
| field | fuzz, learning rate | .055/.55 → .018/.18 | .228 → .296 |

The integration test stakes 1,024 distinct one-step forecasts through the
real agent, checks misses and subsequent keeps after a synthetic offset,
and feeds measured rewards and settled bet flags to SPSA. A second fixture
feeds four slots' shared numeric reward and real bet flags to `swarm` under
synthetic sinusoidal drift. It checks improvement over frozen calibration
across the entire drift interval. These test the ledger boundary, not process
scheduling or full-world throughput.

## Swarm: regional credit without supplied links

1. Group channels by identical first returns. Dither calibrated commands for
   96 ticks. For each output, search all other members of its group as possible
   incoming links. Fit the sum of predicted payoffs to the observed sum,
   first minimizing residual variance, then clipped squared error. Alternate
   link selection with fitting one pooled signed coefficient on a symmetric
   grid. Approximate the inverse by following learned edges for five terms.
   A separate test uses interleaved groups with directed cycles and negative
   mixing. Neither the world graph nor a coupling coefficient is supplied.
2. A .115 drop from peak smoothed return starts a population at each calibrated
   gain. Each niche holds 17 gain bins in each direction, laid out as a ring
   so that transporting mass reflects at the ends. Advance by elapsed ticks
   on activation; probe the interpolated dominant peak with a random sign.
3. Score each candidate with the public payoff function. Subtract other
   channels' predicted means from the observed group sum. Scale selection
   by their uncertainty, discount ambiguous cues near running thresholds,
   mix opposite directions, inject uniform mass and renormalize. Three
   consecutive deep misses in population reward mirror the distributions
   and reset direction confidence. No phase labels or timers drive shocks.

The configuration is shared across tracks and sizes. Development used only
31/47/59, including a 32-organ sweep over transport speed, selection strength,
probe size and reversal rate, followed by grid resolution, interpolation and
calibration comparisons. An early sampled-trajectory variant lost diversity;
the grid retains both directions. The frozen values are in `arms/swarm.go`.
This is model-based search: it assumes a familiar calibration window,
equal rewards within stable regions, sparse linear cross-talk, a shared
coefficient, bounded smooth drift and possible polarity reversals. It can
misidentify links, mistake a reward slump for a reversal or confuse a cue
error with drift. Calibration is a one-off compute burst included in mean
time; the tournament does not establish a worst-case latency bound.
