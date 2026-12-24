# pendulum on hh v0 (33fc508)
Conditions: original `PendulumWorld` (ladder plant, 500 Hz, 3000 ticks = 6 s), **lockstep**, 4-core machine shared with other agents, 24 Dec 2026.
No modified harness version had landed when these ran; only v0 is measured. No real-time run was made.
Mind: **scripted** (`minds/repair.py`: reads only the log, wake packet and body; picks the actuator sign that explains the last ticks). It was written knowing that sign flips are the fault class. No live mind was run.
Controller: swing-up planned offline (multi-start DDP on the public MJCF; analytic model matches MuJoCo to 1e-13), time-varying LQR tracking, LQR balance, C `.so` + table, written by an agent that had read world.py/gate.py. Seeds 1-6 stopped the plan search (a plan was kept if 6/6), so they are training seeds; 7-12 are held out.
Published numbers are NOT comparable: BENCHMARKS.md section 3 is the black-box real-time ladder (naked Opus 5.5 solved 7 links, embody v2 solved 5, 60 min, no source access). I found no published table for this lockstep gate, so the reference is the original gate.py on the same body without hh.

## Does it solve? (rule: >= 5/6)
| links | original gate, no hh (seeds 1-6) | guard at default tol (false alarms / flip triggers) | hh v0 1-6 | hh v0 7-12 | hh tick p50 / p99 ms, one seed |
|---|---|---|---|---|---|
| 2 | 6/6 ACCEPT | 0 / 50 | 6/6 | 6/6 | 2.26 / 7.50 |
| 3 | 6/6 ACCEPT | 0 / 31 | 6/6 | 6/6 | 1.81 / 6.34 |
| 4 | 6/6 ACCEPT | 0 / 33 | 6/6 | 6/6 | 0.67 / 2.18 |
| 5 | 6/6 ACCEPT | 0 / 26 | 6/6 | 6/6 | 0.77 / 2.43 |
| 6 | 6/6 ACCEPT | 0 / 17 | 6/6 | 6/6 | 1.15 / 3.77 |
| 7 | 6/6 solved, gate **REJECT** on guard | **33** / 18 | 6/6 | 6/6 | 0.83 / 3.80 |
| 8 | 0/6 (2 plans tried) | - | not run | not run | - |
The solving arm bets only `{"t": t+1}`. That is a vacuous bet: 0 wakes, 100% fresh acts, and blind to every physical fault. Latency tracks machine load, not link count. p99 is over the 2 ms tick in 63 of 72 clean episodes, so do not read this as a 500 Hz real-time pass.
8 links: likely 1e-5 observation rounding times LQR gains near 8e4 saturating the force; not tested with a filter.

## Q1. The predict guard as exact expect/within
| arm (nominal seeds 1-6) | links | solved | misses = false wakes per episode |
|---|---|---|---|
| exact `vx` one tick ahead, every tick | 2 | 6/6 | 659-741 of 2999 bets |
| same | 3 | 6/6 | 725-780 of 2999 |
| exact `vx` within 10 | 2 | **0/6** | 67-82 of 299 |
| same | 3 | **0/6** | 67-89 of 299 |
| exact `upright:true` once balanced | 2, 3 | 6/6 | 0 |
| tolerance checked inside the reflex, `{}` to wake (`self`) | 2-6 | 6/6 | 0 |
| same, default tol | 7 | 6/6 | 27-40 |
| same, tol = 2x max nominal error on seeds 1-6, tested on 7-12 | 2-7 | 6/6 each | 0 |
No: the numeric guard cannot be written in v0. The model is right to 1e-4 (2 links, 10 ticks) and exact match still fails about a quarter of the time on the last rounded digit.
`within: 10` also means "at any tick up to 10", not "at tick 10". The bench guard means the latter.

## Q2. Does an open bet gag the actuator?
Yes. While a bet is pending hh sends `null`, which the original world reads as u=0.
| bet length K | whole episode, null=0 (2 / 3 links) | K-bets only once balanced (2 / 3) | ablation null=hold last u (2 / 3) |
|---|---|---|---|
| 2 (50% fresh) | 6/6, **0/6** (4, 5, 6, 7 links: 0/6) | 6/6, 6/6 | 6/6, 6/6 |
| 5 (20%) | 0/6, 0/6 | 0/6, 1/6 | 6/6, 6/6 |
| 10 (10%) | 0/6, 0/6 | 0/6, 0/6 | 6/6, 6/6 |
These bets are `{"t": t+K}`, so they never miss: the loss is purely the gag. Scaling u by K did not rescue 5 (2 links) or 2 and 5 (3 links).
`hold` is an adapter ablation, not the original world's behaviour.

## Q3. Polarity flip: wake + repair (seeds 1-6 unless said; recovered = 1.5 s upright after the flip, no out-of-bounds)
| arm | links | flip at 1500: wake delay, ticks | recovered | flip at 500: recovered |
|---|---|---|---|---|
| clock | 2, 3 | never wakes | 0/6, 0/6 | 0/6, 0/6 |
| `upright:true` | 2 | 66-89 | 0/6 (5/6 with a 12 s episode) | 0/6, never wakes |
| `upright:true` | 3 | 43-49 | 0/6 | 0/6, never wakes |
| `upright:true` | 4, 5, 6, 7 | 20-35 | 0/6 each | not run |
| tolerance in reflex, no mind | 2, 3 | 15-55 | 0/6, 0/6 | 0/6, 0/6 |
| tolerance in reflex + repair | 2 | 30-55 | **6/6** | **6/6** |
| same | 3 | 15-20 | **6/6** | **6/6** |
| same | 4 | 10-15 | **6/6** | **6/6** |
| same | 5 | 10-15 | **6/6** | **6/6** |
| same | 6 | 5-10 | **6/6** | 5/6 |
| same (many false wakes) | 7 | 5-10 | 1/6 | 6/6 |
| calibrated tol + repair, seeds **7-12** | 2-6 | 5-45 | **6/6 each** | not run |
| same | 7 | 5-10 | 1/6 | not run |
| exact `vx` + repair, unlimited wakes (3 seeds) | 2, 3 | 1 | 3/3, 3/3 | not run |
| exact `vx` + repair, `--max-wakes 20` (3 seeds) | 2, 3 | 1, but the cap was spent | **0/3, 0/3** | not run |
Lockstep freezes the world while the mind works. In real time the pole falls within about 0.2 s, so this shows that detection and swap work, not that a real LLM would be in time.

## Failures by primitive
- **expect** (exact, `holds()`): 659-780 false wakes per nominal episode. Fix: per-key tolerance in `expect`, e.g. `tol: {vx: 0.06}`.
- **within**: "any time up to N". Fix: an `at: N` (or `horizon`) that is judged only on tick N.
- **blocking** (one pending bet per subject, `propose` skipped while it is open): any bet longer than 1 tick removes control. Fix: separate the bet from the act, so a guard can stay open while acts continue, with overlapping bets allowed. Holding the last act is a weaker fix; it was enough here for 2 and 3 links.
- **choose** drops a proposal whose `expect` already holds (from the source): a steady state such as `upright:true` cannot be staked alone. I had to add `t: t+1` to every bet. Fix: exempt maintenance bets.
- **wake / --max-wakes**: false wakes and real ones share one budget, so 20 false wakes left no mind for the flip. Fix: with tolerance this mostly goes away; otherwise rate-limit per bet id.
- **Laplace score**: no effect here, since every arm offers a single proposal. In the `self` workaround it stays at 100% kept through the fault, because the violation never reaches the ledger as a miss.
- **replay / log**: 1.4 MB per 6 s episode. Each wake re-reads the whole log (`hist.tail`); with unlimited wakes, seed-1 tick p99 was 205 ms (2 links), mind time included.
- **gate, swap**: worked. Each repaired episode promoted exactly once and "unchanged" bodies were rejected. The promoted sign was not checked separately; recovery is the evidence. until, void: not exercised.

## Reproduce
`run.py --hh <harness> --links 2 --arm clock|exact1|exact10|gagK|balK|disc|self --seeds 1-6 [--flip 1500 --mind repair] --out f.json`; batches: cells.sh, flips.sh, bal.sh, high.sh, cal.sh; all rows: results/TABLE.txt; plans: offline/plan.py (2, 3 links), plan2.py (4-7), then export.py.

## Improved harness (`pick`), added later
Two bets that base cannot make. `band` is the bench's own guard: `vx` and `tip_z` inside a range 10 ticks ahead, acting on every tick (`steer`). `band1` bets on `vx` one tick ahead, within 0.005, with a new bet on every tick. The tolerance was picked on seeds 13 and 14.

| Links | balanced, `band1`, seeds 1-6 / 7-12 | flip at 1500, `band` | flip at 1500, `band1` | flip at 500, `band1` | wake delay, `band1`, ticks |
|---|---|---|---|---|---|
| 2 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 20 to 66 |
| 3 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 8 to 16 |
| 4 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 4 to 7 |
| 5 | 6/6, 6/6 | 5/6, 6/6 | 6/6, 6/6 | 6/6, 6/6 | 2 to 9 |
| 6 | 6/6, 6/6 | 1/6, 2/6 | 6/6, 6/6 | 6/6, 6/6 | 1 to 4 |
| 7 | 6/6, 6/6 | 0/6, 0/6 | 4/6, 5/6 | 6/6, 6/6 | 1 |

No false wake in any `band1` run. `control` gives the same recoveries as `pick` with `band` on seeds 1-6. Two things differ between the arms: `band1` also uses `minds/repair_fast.py`, which weighs the newest tick most. The first `band` flip runs (files without `fixedmind`) scored 0/6 from 4 links up because the repair script ignored `steer` actions. That was the script's fault, not the harness's.
