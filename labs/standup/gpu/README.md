# GPU dojo: search cheaply, qualify in the kitchen

This lab accelerates **one part** of the recovery curriculum: a 384 ms (192
step) K2 leg swing and follow-through. It is not a replacement for the
[continuous recovery body](../RECOVERY.md). An independent copy can start at
a saved decision point. There are no resets inside a rollout. Nothing here
connects to the running kitchen or changes its controller.

## First RTX 4090 measurements

Each branch runs a 43-motor PD controller, joint interpolation, physics and
validity checks on the device. CUDA graph capture amortises dispatch. The
median of three warm batches includes loading the starting states, changing
friction and strength, synchronisation and reading back six samples. It
excludes compilation, search, CPU qualification, and upstream work to reach
K2. The throughput sweep cycles through 192 distinct start/action pairs;
additional GPU lanes are **not** new evidence of robustness.

| Parallel worlds | Capsule steps/s | Convex hull steps/s |
|---:|---:|---:|
| 1 | 1,262 | 911 |
| 16 | 15,365 | 9,814 |
| 64 | 56,513 | 35,188 |
| 256 | 214,151 | 129,114 |
| 512 | 381,664 | 225,783 |
| 1,024 | 650,975 | 380,518 |
| **4,096** | **1,017,561** | **565,565** |
| 8,192 | 917,773 | 535,525 |

The six-process reference drill ran at 9,552 steps/s in the full kitchen,
55,279 on the capsule model and 27,427 on the hull model. At 4,096 worlds
that's **106.5× / 59.2×** relative to the kitchen, or **18.4× / 20.6×**
relative to CPU on the same reduced models. These are throughput ratios, not
latency or full training speedups. The two CPU environments are MuJoCo 3.3.1;
GPU uses MuJoCo Warp 4.2.0. The machine was shared with other CPU experiments.
1,000× the matched full-kitchen rate would require ~9.55 million steps/s.

The 3.3.1 binary kitchen cannot load directly in 4.2.0. `extract.py` rebuilds
physics-only MJCF from its compiled G1 subtree. It checks joint and actuator
ordering, mass, damping, armature and friction loss. Both variants keep the
free pelvis, all motors, self-contact and the floor. They remove fixtures,
other moving objects, visual geometry and sensors. The hull model exports the
original convex vertices; the other approximates each mesh by a capsule.
The GPU does **not** reproduce fixture entrapment. On the first 192 unique
pairs at batch 4,096, median final pelvis errors against the kitchen were
9.11 mm (capsules) and 6.24 mm (hulls); p99 was 17.89 and 14.91 mm. No
invalid lanes or overflow flags were observed in the benchmark. That's not a
guarantee of agreement after a full rise.

## Procedure

1. Branch 32 fresh simulated starts immediately before K2. Compare the same
   six timing choices in three CPU models and the two GPU models. There is
   no early handoff to balance during the fixed-length benchmark.
2. Collect real one-second support outcomes on CPU, including the remaining
   motion and balance reflex. Fit a small ridge readout of short-horizon
   posture. Cross-validate by **start**, not by trajectory. It chose a good
   timing on 22/32 starts (capsules) and 24/32 (hulls), versus 21/32 for
   the inherited timing network. This is calibration, not the final test.
3. Keep the inherited 1,401-parameter JEPA timing selector frozen. Cache its
   decision once per starting state. Evolve bounded symmetric body-joint
   corrections and ±20 ms timing changes. Each batch mixes random exploration
   with mutations and crossover of the 128 highest-ranked candidates. Outer
   search and readout run in NumPy, not on the GPU. All 125,000 candidates face
   the same 32 starts: **4 million short screens**, not 4 million independent
   stands. Reject a candidate with any invalid world. Stop on buffer overflow.
4. Rescore the best 128 in the hull world. Freeze both finalists before the
   CPU referee evaluates the original teacher, the inherited prior, and both
   candidates on 64 further, unseen seeds. Only the predeclared hull finalist
   can settle the experiment bet. It needs more five-second unsupported stands
   and no more invalid cases than the prior. No automatic promotion. A point
   difference by itself is not proof of an improvement.

## Did it transfer?

**No.** The first search completed 4,000,000 capsule screens in 754.39 s
(~1.018M steps/s) without invalid lanes and rescored 128 finalists in the
hull model. On the 64 fresh full-kitchen starts, the original fixed 320 ms
teacher stood for five seconds 9 times, the inherited timing model 29 times,
the capsule winner 19 times, and the nominated hull winner 13 times. The
latter gained three successes and lost 19 versus the prior. The experiment
bet missed; neither correction was promoted. The short-horizon readout's
performance on a choice between six timings did not justify optimising body
poses against it. We subsequently used GPU search for a task whose **actual
physical outcome** fits a short window: [rolling onto the back](../ALLPOSE.md).

## Reproduce locally

Use a fresh private `G` outside the checkout, a completed or frozen recovery
campaign `R` with its `rig`, `teacher`, `kernel` and `jepa.json`, and the
original benchmark Python executable `CPU`. Local assets and weights are not
distributed. Do not append a second search to an already examined audit set.

```bash
set -euo pipefail
export OPENBLAS_NUM_THREADS=1 OMP_NUM_THREADS=1
LAB=$PWD/labs/standup/gpu
mkdir -m700 "$G"
uv venv --python 3.11 "$G/venv"
GPU=$G/venv/bin/python
uv pip install --python "$GPU" mujoco-warp==4.2.0 warp-lang==1.20.1 numpy==2.4.6
"$CPU" -B "$LAB/extract.py" "$R/rig" "$G/models"
for world in full hull capsule; do
  "$CPU" -B "$LAB/cases.py" "$R" "$G" --world "$world"
done
for world in capsule hull; do
  "$GPU" -B "$LAB/batch.py" "$G" --world "$world" | tee -a "$G/sweep.log"
  "$GPU" -B "$LAB/batch.py" "$G" --world "$world" --sizes 2048 4096 8192 | tee -a "$G/scale.log"
done
"$CPU" -B "$LAB/verify.py" "$R" "$G"
GPU_ROOT="$G" "$GPU" -B "$LAB/test_gpu.py"
cp -a "$R/kernel" "$G/kernel"
PYTHONPATH="$G/kernel" python3 -B "$LAB/flight.py" "$G" "$R" "$GPU" "$CPU"
```

Use `--genomes 256` on `flight.py` for a smaller search. The search targets a
single RTX 4090 on GPU 0; it checks temperature and available device memory
periodically and stops at 81°C or below 4 GiB free. `search.json` reports the
current stage, not an outcome. `finalists.json` freezes the nominations.
`audit.jsonl` and `verdict.json` give the physical evidence. The separate
`home/events.jsonl` records the account, intent, bet, nominations and verdict;
a failed experiment must not be interpreted as a kept bet.
